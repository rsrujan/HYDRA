import csv
import os
import sqlite3
from contextlib import asynccontextmanager
from typing import Literal
from functools import lru_cache
from xml.etree.ElementTree import ParseError

from shapely.errors import GEOSException

import networkx as nx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from backend.api import operations
from backend.engine.flood_risk_engine import BASE_DIR, Router, load_graph
from backend.engine.hazard_manager import initialize_file, load_active_reports
from backend.engine.report_submission import submit_hazard_report
from backend.engine.rainfall_exposure import calculate_exposure
from backend.engine import environmental_assessment as assessment
from backend.engine import hotspot_proximity, route_features, water_proximity
from backend.engine import environmental_route, segment_cache
from backend.engine.prepared_segments import MissingLayer, SegmentStore
from backend.engine.low_points import find_low_points
from backend.engine.terrain_slope import calculate_slopes
from backend.services import weather_backup
from backend.services.forecast_log import log_forecast_error
from backend.services import elevation_service, rainfall_service, weather_service


@asynccontextmanager
async def lifespan(app):
    initialize_file()
    app.state.router = Router(load_graph())
    app.state.segment_store = SegmentStore(app.state.router)
    handlers = operations.configure()
    try:
        yield
    finally:
        for handler in handlers:
            operations.LOG.removeHandler(handler)
            handler.close()


app = FastAPI(title="HYDRA • Madhapur routing demo", version="2.0.0", lifespan=lifespan,
              openapi_url=None if os.getenv("HYDRA_DOCS") == "0" else "/openapi.json")
app.add_middleware(operations.Operations)


@app.get("/weather", responses={503: {"description": "Weather unavailable"}})
def current_weather(display_backup: bool = False):
    """Madhapur model estimates for display only. Routing is independent."""
    try:
        weather = weather_service.get_weather()
    except weather_service.WeatherUnavailable as exc:
        log_forecast_error("weather", exc)
        if display_backup:
            backup = weather_backup.current()
            if backup is not None:
                return backup
        raise HTTPException(
            status_code=503, detail="Weather unavailable. Try again later."
        ) from exc
    return {
        **weather.model_dump(),
        "source": "Open-Meteo",
        "timezone": "Asia/Kolkata",
        "current_units": weather_service.UNITS,
        "affects_routing": False,
    }


@app.get("/rainfall", responses={503: {"description": "Rainfall unavailable"}})
def recent_rainfall(display_backup: bool = False):
    """Madhapur rainfall over completed 3, 6 and 24 hour windows in IST.

    Missing older hours leave affected totals, averages and exposure null.
    Exposure is experimental, has no effect on routing and is not a flood probability.
    """
    try:
        summary = rainfall_service.get_recent_rainfall()
        exposure = calculate_exposure(summary)
    except (weather_service.WeatherUnavailable, ValueError) as exc:
        log_forecast_error("rainfall", exc)
        if display_backup:
            backup = weather_backup.history()
            if backup is not None:
                return backup
        raise HTTPException(
            status_code=503, detail="Rainfall unavailable. Try again later."
        ) from exc
    return {**summary, "exposure": exposure}


class Payload(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")


class HazardRequest(Payload):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    severity: float = Field(ge=0, le=1)
    radius: float = Field(default=100, gt=0, le=2000)
    expiry_hours: float = Field(default=24, ge=1 / 60, le=168)


class RouteRequest(Payload):
    start_latitude: float = Field(ge=-90, le=90)
    start_longitude: float = Field(ge=-180, le=180)
    destination_latitude: float = Field(ge=-90, le=90)
    destination_longitude: float = Field(ge=-180, le=180)


class TerrainRequest(RouteRequest):
    route_type: Literal["shortest", "risk_aware"] = "shortest"


@app.exception_handler(sqlite3.Error)
async def unavailable(request, exc):
    operations.log_error("report_storage_error", exc)
    return JSONResponse(
        status_code=503, content={"detail": "Report storage unavailable. Please retry."}
    )


@app.get("/health")
def health_check():
    g = app.state.router.g
    return dict(
        status="running",
        project=app.title,
        road_network_loaded=True,
        report_writes=operations.writes_enabled(),
        nodes=len(g),
        edges=g.number_of_edges(),
        excluded_edges=g.graph["excluded"],
        active_reports=len(load_active_reports()),
    )


@app.get("/hazards")
def get_hazards():
    reports = load_active_reports()
    return dict(
        total_active_reports=len(reports),
        reports=[dict(r, original_severity=r["severity"]) for r in reports],
    )


@app.post("/hazards")
def create_hazard(request: HazardRequest):
    if not operations.writes_enabled():
        raise HTTPException(403, "Report submissions are disabled for this demo.")
    if not (
        17.435 <= request.latitude <= 17.462 and 78.377 <= request.longitude <= 78.406
    ):
        raise HTTPException(400, "Choose a location inside the Madhapur demo area.")
    report = submit_hazard_report(**request.model_dump())
    return dict(message="Manual report saved", report=report)


@app.post("/routes")
def calculate_routes(request: RouteRequest):
    try:
        return app.state.router.compare(
            (request.start_latitude, request.start_longitude),
            (request.destination_latitude, request.destination_longitude),
            load_active_reports(),
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except nx.NetworkXNoPath as e:
        raise HTTPException(
            404, "No connected driving route between these junctions."
        ) from e


class EnvironmentalRouteRequest(RouteRequest):
    model_config = ConfigDict(strict=True)
    layer: Literal["water", "wetland", "stream", "hotspot"] = "water"
    factor: float = Field(default=0.0, ge=0, le=10)


@app.post("/routes/environmental", responses={
    400: {"description": "Invalid road endpoints"},
    404: {"description": "No connecting route"},
    503: {"description": "Reports or segment data unavailable"},
})
def environmental_routes(request: EnvironmentalRouteRequest):
    """Experimental comparison using a single snapshot of active demo/manual reports."""
    router = app.state.router
    start = (request.start_latitude, request.start_longitude)
    end = (request.destination_latitude, request.destination_longitude)
    try:
        if router.snap(start)[0] == router.snap(end)[0]:
            raise ValueError("Select two different road nodes")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    try:
        rows = app.state.segment_store.get(request.layer)
        reports = load_active_reports()
        result = environmental_route.compare(
            router, rows, start, end, reports, layer=request.layer, factor=request.factor
        )
    except MissingLayer as exc:
        raise HTTPException(503, str(exc)) from exc
    except nx.NetworkXNoPath as exc:
        raise HTTPException(404, "No connected driving route between these junctions.") from exc
    except (OSError, ValueError, KeyError, TypeError, OverflowError, csv.Error,
            ParseError, GEOSException, nx.NetworkXError) as exc:
        operations.log_error("comparison_error", exc)
        raise HTTPException(503, "Environmental route comparison unavailable.") from exc

    for route in result["routes"].values():
        del route["edges"]
    return dict(**result, hazard_data_type="simulated_and_manual_demo_reports",
                interpretation="Experimental proximity comparison. Flood conditions and road safety are unknown.")


@app.post("/terrain", responses={
    400: {"description": "Invalid trip or unsampleable route"},
    404: {"description": "No connected driving route"},
    503: {"description": "Elevation or report service unavailable"},
})
def route_terrain(request: TerrainRequest):
    """Analyse one route using current reports. Terrain never changes route costs.

    Sample coordinates are sent to Open-Meteo. The returned geometry identifies
    the route analysed, which may change as reports expire or arrive.
    """
    comparison = calculate_routes(request)
    route = comparison[request.route_type + "_route"]
    try:
        samples = elevation_service.sample_route(app.state.router, route["coordinates"])
    except ValueError as exc:
        raise HTTPException(400, "Cannot sample this route.") from exc

    try:
        profile = elevation_service.terrain_profile(samples)
        points = profile["samples"]
        slopes = calculate_slopes(points)
        if len(points) < 3:
            lows = {
                "affects_routing": False,
                "interpretation": "At least three samples are needed to identify local minima.",
                "candidate_count": None,
                "candidates": None,
            }
        else:
            lows = find_low_points(points)
            by_distance = {p["distance_m"]: p for p in points}
            for candidate in lows["candidates"]:
                for side in ("start", "end"):
                    point = by_distance[candidate[side + "_m"]]
                    candidate[side] = {k: point[k] for k in ("latitude", "longitude")}
    except (elevation_service.ElevationUnavailable, ValueError, OverflowError) as exc:
        raise HTTPException(503, "Terrain unavailable. Try again later.") from exc

    return {
        "route_type": request.route_type,
        "route_coordinates": route["coordinates"],
        "snap_metres": comparison["snap_metres"],
        "affects_routing": False,
        "profile": profile,
        "slopes": slopes,
        "low_points": lows,
    }


@lru_cache(maxsize=1)
def water_snapshot():
    """Cache only successful reads of the local, immutable OSM snapshot."""
    try:
        return water_proximity.extract_water()
    except (OSError, ParseError, KeyError, TypeError, ValueError, GEOSException) as exc:
        raise HTTPException(503, "Mapped water features unavailable.") from exc


@app.get("/water/features")
def water_features():
    """Return the local GeoJSON inventory with OpenStreetMap attribution."""
    return water_snapshot()


@app.post("/water/proximity")
def route_water(request: TerrainRequest):
    """Measure minimum horizontal distances along the selected route in metres.

    Null means that feature type is absent from the snapshot. The closest
    points describe map geometry only. No estimate of flooding is made.
    """
    comparison = calculate_routes(request)
    coords = comparison[request.route_type + "_route"]["coordinates"]
    layer = water_snapshot()
    try:
        result = water_proximity.route_proximity(coords, layer)
    except (ValueError, GEOSException) as exc:
        raise HTTPException(503, "Water proximity unavailable.") from exc
    return dict(**result, route_type=request.route_type, route_coordinates=coords,
                source=layer["attribution"], feature_count=len(layer["features"]))


@app.post("/environmental-assessment", responses={
    400: {"description": "Invalid trip or unsampleable route"},
    404: {"description": "No connected route"},
    503: {"description": "Required environmental service unavailable"},
})
def environmental_assessment(request: TerrainRequest):
    """Explore one route using current reports. Sends sample coordinates to Open-Meteo.

    Scores are experimental and excluded from route selection. Missing components
    are omitted from the weighted mean. Compare only like-for-like inputs.
    """
    terrain = route_terrain(request)
    rain = recent_rainfall()
    layer = water_snapshot()
    try:
        sites = hotspot_proximity.reviewed()
        features = route_features.build_rows(
            terrain["profile"]["samples"], rain, layer, mode="live"
        )
        for row in features:
            row["route_type"] = request.route_type
        rows = assessment.assess(features, sites)
    except (OSError, csv.Error, ValueError, KeyError, TypeError, OverflowError, GEOSException) as exc:
        raise HTTPException(503, "Environmental assessment unavailable.") from exc

    return {
        "experimental": True, "affects_routing": False,
        "interpretation": "Relative indicator only. Flood probability and road safety are unknown.",
        "route_type": request.route_type, "route_coordinates": terrain["route_coordinates"],
        "snap_metres": terrain["snap_metres"], "sample_count": len(rows),
        "rain_end_ist": rain["end"], "rain_area": rain["requested"],
        "sources": {"terrain": terrain["profile"]["source"], "rain": rain["source"],
                    "water": layer["attribution"]},
        "verified_sites": len(sites), "weights": assessment.WEIGHTS,
        "depth_reference_m": assessment.DEPTH_REFERENCE_M, "decay_m": assessment.DECAY_M,
        "missing_counts": {key: sum(row[key] is None for row in rows)
                           for key in assessment.WEIGHTS},
        "samples": rows,
    }


app.mount("/", StaticFiles(directory=BASE_DIR / "frontend", html=True), name="frontend")
