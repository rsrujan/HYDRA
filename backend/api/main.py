import logging
import sqlite3
from contextlib import asynccontextmanager

import networkx as nx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from backend.engine.flood_risk_engine import BASE_DIR, Router, load_graph
from backend.engine.hazard_manager import initialize_file, load_active_reports
from backend.engine.report_submission import submit_hazard_report
from backend.engine.rainfall_exposure import calculate_exposure
from backend.services import rainfall_service, weather_service


@asynccontextmanager
async def lifespan(app):
    initialize_file()
    app.state.router = Router(load_graph())
    yield


app = FastAPI(title="HYDRA • Madhapur routing demo", version="2.0.0", lifespan=lifespan)


@app.get("/weather", responses={503: {"description": "Weather unavailable"}})
def current_weather():
    """Madhapur model estimates for display only. Routing is independent."""
    try:
        weather = weather_service.get_weather()
    except weather_service.WeatherUnavailable as exc:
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
def recent_rainfall():
    """Madhapur rainfall over completed 3, 6 and 24 hour windows in IST.

    Missing older hours leave affected totals, averages and exposure null.
    Exposure is experimental, has no effect on routing and is not a flood probability.
    """
    try:
        summary = rainfall_service.get_recent_rainfall()
        exposure = calculate_exposure(summary)
    except (weather_service.WeatherUnavailable, ValueError) as exc:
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


@app.exception_handler(sqlite3.Error)
async def unavailable(request, exc):
    logging.exception("Report storage error")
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


app.mount("/", StaticFiles(directory=BASE_DIR / "frontend", html=True), name="frontend")
