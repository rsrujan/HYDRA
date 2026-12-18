"""Start an isolated local server and exercise it from Chromium."""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.api.main import app
from backend.engine import hazard_manager
from backend.engine.terrain_slope import demo_samples
from backend.services import elevation_service, rainfall_service, weather_service as weather
from unittest.mock import patch

# Exercise the actual FastAPI endpoint without a network dependency in CI.
sample = weather.Weather(
    latitude=17.469244, longitude=78.35907, elevation=574,
    current=weather.Values(time="2026-12-16T14:15", interval=900, temperature_2m=29,
                           relative_humidity_2m=38, precipitation=0, rain=0, showers=0)
)

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    os.environ.pop("WEATHERAPI_KEY", None)  # Never call a real backup during UI tests.
    os.environ["HYDRA_DB"] = str(Path(tmp) / "test.db")
    hazard_manager.HAZARD_FILE = Path(tmp) / "none.csv"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0))
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    for _ in range(600):
        if server.started:
            break
        if not worker.is_alive():
            raise RuntimeError("Server failed")
        time.sleep(0.1)
    port = server.servers[0].sockets[0].getsockname()[1]
    browser = p.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
    page = browser.new_page(viewport=dict(width=1440, height=1000))
    page.set_default_timeout(25000)
    page.clock.install()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    provider = patch.object(weather, "get_weather", return_value=sample)
    weather_call = provider.start()
    dry = {
        "source": "test", "requested": [17.4483, 78.3915],
        "timezone": "Asia/Kolkata", "end": "2026-12-16T22:00", "affects_routing": False,
        "rainfall_3h_mm": 0, "rainfall_6h_mm": 0, "rainfall_24h_mm": 0,
        "average_intensity_mm_per_hour": {"3": 0, "6": 0, "24": 0},
    }
    wet = {
        **dry, "rainfall_3h_mm": 50, "rainfall_6h_mm": 80, "rainfall_24h_mm": 100,
        "average_intensity_mm_per_hour": {"3": 16.667, "6": 13.333, "24": 4.167},
    }
    rain_provider = patch.object(rainfall_service, "get_recent_rainfall", return_value=dry)
    rain_call = rain_provider.start()
    page.goto(f"http://127.0.0.1:{port}/")
    page.wait_for_selector(".leaflet-roads-pane path")

    def click(name):
        page.click("#" + name)

    page.wait_for_selector('.weather[data-state="ready"]')
    assert page.inner_text("#wx-temp") == "29°C"
    assert page.inner_text("#wx-total") == "0 mm"
    assert "14:15 IST" in page.inner_text("#weather-status")
    click("show-rain")
    page.wait_for_selector('.rainfall[data-state="ready"]')
    assert page.inner_text("#rain-3") == "0 mm"
    assert page.inner_text("#rain-score") == "0.00 / 1"
    assert "22:00 IST" in page.inner_text("#rain-status")
    rain_call.return_value = {
        **wet, "rainfall_24h_mm": None,
        "average_intensity_mm_per_hour": {"3": 16.667, "6": 13.333, "24": None},
    }
    page.clock.fast_forward(300000)  # Exercise the five-minute automatic refresh.
    page.wait_for_selector('.rainfall[data-state="partial"]')
    assert page.inner_text("#rain-6") == "80 mm"
    assert page.inner_text("#rain-24") == page.inner_text("#rain-score") == "—"
    assert not page.is_visible("#rain-meter")
    rain_call.side_effect = weather.WeatherUnavailable("offline")
    click("rain-refresh")
    page.wait_for_selector('.rainfall[data-state="error"]')
    assert page.inner_text("#rain-6") == "—"
    weather_call.side_effect = weather.WeatherUnavailable("offline")
    click("show-weather")
    click("weather-refresh")
    page.wait_for_selector('.weather[data-state="error"]')
    assert page.inner_text("#wx-total") == "—"
    fallback = {"source": "WeatherAPI.com", "fallback": True, "affects_routing": False,
                "timezone": "Asia/Kolkata"}
    with patch("backend.services.weather_backup.current", return_value={
        **fallback, "current_units": weather.UNITS,
        "current": {**sample.current.model_dump(), "interval": None, "rain": None, "showers": None}
    }):
        click("weather-refresh")
        page.wait_for_selector("#weather-backup:visible")
        assert page.inner_text("#wx-rain") == "—"
        assert page.inner_text("#wx-total") == "0 mm"
    click("show-rain")
    with patch("backend.services.weather_backup.history", return_value={
        **fallback, "last_hour_label": "2026-12-16T12:00",
        "precipitation_mm": {"3": 6, "6": 7, "24": None}
    }):
        click("rain-refresh")
        page.wait_for_selector("#rain-backup:visible")
        assert page.inner_text("#rain-3") == "6 mm"
        assert page.inner_text("#rain-24") == page.inner_text("#rain-score") == "—"
        assert not page.is_visible("#rain-meter")
    click("show-weather")
    click("calculate-btn")
    page.wait_for_selector("#results:not(.hidden)")
    previous = page.inner_text("#results")
    click("show-rain")
    rain_call.side_effect = None
    rain_call.return_value = wet
    click("rain-refresh")
    page.wait_for_selector('.rainfall[data-state="ready"]')
    assert page.inner_text("#rate-3") == "16.667 mm/h"
    assert page.inner_text("#rain-score") == "0.72 / 1"
    assert page.is_visible("#rain-meter")
    assert page.locator("#rain-meter").evaluate("m => m.value") == 0.72
    assert page.inner_text("#results") == previous
    print("Rainfall recovery passed")
    weather_call.side_effect = None
    weather_call.return_value = sample.model_copy(update={
        "current": sample.current.model_copy(update={"precipitation": 3.5, "rain": 3.0, "showers": 0.5})
    })
    click("show-weather")
    click("weather-refresh")
    page.wait_for_selector('.weather[data-state="ready"]')
    assert page.inner_text("#wx-total") == "3.5 mm"
    assert page.inner_text("#results") == previous
    print("Weather recovery passed")
    print(page.inner_text("#results"))
    click("open-report")
    click("pick-hazard")
    click("map")
    page.wait_for_selector("dialog[open]")
    assert page.input_value("#lat")
    page.fill("#radius", "0")
    click("send-report")
    assert page.locator("#radius:invalid").count()
    page.fill("#radius", "110")
    page.fill("#lat", "0")
    click("send-report")
    page.wait_for_selector('#report-error:has-text("Madhapur")')
    page.fill("#lat", "17.4496259")
    page.fill("#lng", "78.3958652")
    page.locator("#severity").fill("0.95")
    with page.expect_response("**/routes") as resp:
        click("send-report")
    assert resp.value.ok
    page.wait_for_selector("#results:not(.hidden)")
    page.wait_for_selector('.hazard-item:has-text("UNVERIFIED")')
    print(page.inner_text("#results"))
    assert page.inner_text("#summary") == "Different routes"
    assert page.locator(".leaflet-overlay-pane path").count() >= 3
    click("show-terrain")
    assert not page.is_visible("#weather-panel")
    assert page.is_enabled("#terrain-load")
    original = page.inner_text("#results")
    with patch.object(elevation_service, "get_elevations") as fetch:
        fetch.side_effect = elevation_service.ElevationUnavailable("offline")
        click("terrain-load")
        page.wait_for_selector('#terrain-status[data-error="true"]')
        assert page.inner_text("#results") == original
        def changed_route(route):
            route.fulfill(json={"route_type": "shortest", "route_coordinates": []})

        page.route("**/terrain", changed_route)
        click("terrain-load")
        page.wait_for_selector('#terrain-status:has-text("Route changed")')
        assert not page.is_visible("#terrain-data")
        page.unroute("**/terrain")
        fetch.side_effect = lambda samples: [570] * len(samples)
        page.select_option("#terrain-route", "risk_aware")
        with page.expect_response("**/terrain") as terrain:
            click("terrain-load")
        assert terrain.value.json()["route_type"] == "risk_aware"
        page.wait_for_selector("#terrain-data")
        assert "No local minima" in page.inner_text("#terrain-lows")
        page.select_option("#terrain-route", "shortest")
        assert not page.is_visible("#terrain-data")
        fetch.side_effect = None
        fetch.return_value = [p["elevation_m"] for p in demo_samples()]
        click("terrain-load")
        page.wait_for_selector("#terrain-data")
        assert page.locator(".terrain-low").count() == 4
        page.locator("#toggle-shortest").evaluate("el => el.click()")
        assert page.is_visible("#terrain-layer-note")
        assert page.locator(".terrain-low").count() == 0
        page.locator("#toggle-shortest").evaluate("el => el.click()")
        assert not page.is_visible("#terrain-layer-note")
        assert "18 m ascent" in page.inner_text("#terrain-stats")
        page.locator("#terrain-lows button").last.click()
        assert "562 m" in page.inner_text("#profile-readout")
        page.locator("#profile-index").press("Home")
        assert "578 m" in page.inner_text("#profile-readout")
        click("show-terrain")
        assert not page.is_visible("#terrain-panel")
        assert page.locator(".terrain-low").count() == 0
        click("show-terrain")
        assert page.locator(".terrain-low").count() == 4
    # Verify and warm the shared inventory before simulating a failed browser read.
    assert page.request.get(f"http://127.0.0.1:{port}/water/features", timeout=60000).ok
    click("show-water")
    page.route("**/water/features", lambda r: r.fulfill(status=503, json={}))
    click("water-load")
    page.wait_for_selector('#water-status[data-error="true"]')
    assert page.inner_text("#results") == original
    page.unroute("**/water/features")
    page.select_option("#water-route", "risk_aware")
    with page.expect_response("**/water/proximity") as water:
        click("water-load")
    assert water.value.json()["route_type"] == "risk_aware"
    page.wait_for_selector("#water-results button")
    page.select_option("#water-route", "shortest")
    assert page.locator("#water-results button").count() == 0
    click("water-load")
    page.wait_for_selector('#water-results button:has-text("298.68 m")')
    assert page.locator("#water-results button").count() == 3
    assert "721.73 m" in page.inner_text("#water-results")
    assert "1060.42 m" in page.inner_text("#water-results")
    page.locator("#water-results button").last.click()
    assert page.locator("#water-results button").last.get_attribute("aria-pressed") == "true"
    page.locator("#water-results button").first.click()
    page.wait_for_timeout(3700)
    for width, height in [(1440, 1000), (390, 844)]:
        page.set_viewport_size(dict(width=width, height=height))
        page.wait_for_timeout(500)
        page.locator("#water-results button").first.click()
        print(width, page.evaluate("document.documentElement.scrollWidth"))
        if os.getenv("CAPTURE"):
            page.screenshot(path=f"/tmp/hydra{width}.png", full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth") <= width
    click("show-env")
    endpoint = "**/environmental-assessment"
    page.route(endpoint, lambda r: r.fulfill(status=503, json={}))
    click("env-load")
    page.wait_for_selector('#env-status[data-error="true"]')
    assert not page.is_visible("#env-data")
    page.unroute(endpoint)
    page.route(endpoint, lambda r: r.fulfill(json={"route_type": "shortest", "route_coordinates": []}))
    click("env-load")
    page.wait_for_selector('#env-status:has-text("Route changed")')
    page.unroute(endpoint)
    with patch.object(elevation_service, "get_elevations") as fetch:
        fetch.side_effect = lambda samples: [570] * len(samples)
        page.select_option("#env-route", "risk_aware")
        click("env-load")
        page.wait_for_selector("#env-data")
        page.select_option("#env-route", "shortest")
        assert not page.is_visible("#env-data")
        fetch.side_effect = None
        fetch.return_value = [p["elevation_m"] for p in demo_samples()]
        rain_call.return_value = dry
        click("env-load")
        page.wait_for_selector("#env-data")
        assert page.locator("#env-bars span").count() == 18
        for _ in range(3):
            page.locator("#env-position").press("ArrowRight")
        assert "0.225" in page.inner_text("#env-summary")
        assert page.locator("#env-values b").first.inner_text() == "0.000"
        assert page.locator("#env-values b").last.inner_text() == "Unavailable"
        assert page.locator(".env-marker").count() == 1
        for width in [1440, 390]:
            page.set_viewport_size(dict(width=width, height=960))
            page.wait_for_timeout(400)
            assert page.evaluate("document.documentElement.scrollWidth") <= width
            if os.getenv("CAPTURE"):
                page.locator("#env-panel").screenshot(path=f"/tmp/env{width}.png")
    print("Environmental assessment passed")
    click("show-terrain")
    assert page.is_visible("#terrain-data")
    assert page.locator(".env-marker").count() == 0
    click("fit-map")
    click("open-report")
    click("cancel-report")

    # Allow the real POST and route calculation, but fail the following feed read.
    def fail_read(route):
        if route.request.method == "GET":
            route.fulfill(status=503, json={"detail": "Refresh unavailable"})
        else:
            route.continue_()

    page.route("**/hazards", fail_read)
    click("open-report")
    page.fill("#lat", "17.451")
    page.fill("#lng", "78.3955")
    click("send-report")
    page.wait_for_selector('#report-status:has-text("Refresh the feed")')
    assert not page.is_visible("#terrain-data")
    assert page.locator(".terrain-low").count() == 0
    assert page.locator("#water-results button").count() == 0
    page.unroute("**/hazards")
    click("refresh-hazards")
    page.wait_for_selector('#hazard-count:has-text("2")')
    page.wait_for_selector("#results:not(.hidden)")
    assert page.locator(".hazard-item").count() == 2
    page.fill("#start-input", "0, 0")
    assert not page.is_visible("#results")
    click("calculate-btn")
    page.wait_for_selector('#toast:has-text("300 m")')
    click("clear-btn")
    # Compare all three paths using the server's isolated report database.
    click("compare-env")
    with page.expect_response("**/routes/environmental", timeout=25000) as zero:
        click("calculate-btn")
    assert zero.value.json()["same_as_risk_aware"]
    page.wait_for_selector("#third-card")
    assert "Shares" in page.inner_text("#third-match")
    page.locator("#compare-factor").fill("5")
    assert not page.is_visible("#results")
    assert page.locator(".third-path").count() == 0
    with page.expect_response("**/routes/environmental") as comparison:
        click("calculate-btn")
    body = comparison.value.json()
    assert body["factor"] == 5 and body["layer"] == "water"
    page.wait_for_selector(".third-path")
    assert page.locator(".route-detail").count() == 3
    assert f'{body["routes"]["environmental"]["combined_cost"]:.2f}' in page.inner_text("#third-card")
    for width in (1440, 390):
        page.set_viewport_size(dict(width=width, height=960))
        page.wait_for_timeout(350)
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        if os.getenv("STAGE8_CAPTURE"):
            page.screenshot(path=f"/tmp/three-{width}.png", full_page=True)
    click("toggle-environmental")
    assert page.locator(".third-path").count() == 0
    click("fit-map")
    assert page.locator(".third-path").count() == 0
    click("toggle-environmental")
    page.wait_for_selector(".third-path")
    page.select_option("#compare-layer", "stream")
    assert not page.is_visible("#results")
    click("calculate-btn")
    page.wait_for_selector('#third-card:has-text("Stream proximity")')
    page.route("**/routes/environmental", lambda r: r.fulfill(status=503, json={}))
    click("calculate-btn")
    page.wait_for_selector('#compare-status:has-text("unavailable")')
    assert not page.is_visible("#results")
    assert page.locator(".third-path").count() == 0
    page.unroute("**/routes/environmental")
    click("compare-env")
    click("calculate-btn")
    page.wait_for_selector("#results:not(.hidden)")
    assert not page.is_visible("#third-card")
    assert not page.is_visible("#env-legend")
    assert page.locator(".route-detail").count() == 0
    click("clear-btn")
    assert page.input_value("#compare-factor") == "0"
    assert not page.is_checked("#compare-env")
    assert not errors, errors
    print("Browser test passed")
    browser.close()
    server.should_exit = True
    worker.join(5)
    rain_provider.stop()
    provider.stop()
