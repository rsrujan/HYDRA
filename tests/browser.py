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
from backend.services import weather_service as weather
from unittest.mock import patch

# Exercise the actual FastAPI endpoint without a network dependency in CI.
sample = weather.Weather(
    latitude=17.469244, longitude=78.35907, elevation=574,
    current=weather.Values(time="2026-12-16T14:15", interval=900, temperature_2m=29,
                           relative_humidity_2m=38, precipitation=0, rain=0, showers=0)
)

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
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
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    provider = patch.object(weather, "get_weather", return_value=sample)
    weather_call = provider.start()
    page.goto(f"http://127.0.0.1:{port}/")
    page.wait_for_selector(".leaflet-roads-pane path")

    def click(name):
        page.click("#" + name)

    page.wait_for_selector('.weather[data-state="ready"]')
    assert page.inner_text("#wx-temp") == "29°C"
    assert page.inner_text("#wx-total") == "0 mm"
    assert "14:15 IST" in page.inner_text("#weather-status")
    weather_call.side_effect = weather.WeatherUnavailable("offline")
    click("weather-refresh")
    page.wait_for_selector('.weather[data-state="error"]')
    assert page.inner_text("#wx-total") == "—"
    click("calculate-btn")
    page.wait_for_selector("#results:not(.hidden)")
    previous = page.inner_text("#results")
    weather_call.side_effect = None
    weather_call.return_value = sample.model_copy(update={
        "current": sample.current.model_copy(update={"precipitation": 3.5, "rain": 3.0, "showers": 0.5})
    })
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
    page.wait_for_timeout(3700)
    for width, height in [(1440, 1000), (390, 844)]:
        page.set_viewport_size(dict(width=width, height=height))
        page.wait_for_timeout(500)
        print(width, page.evaluate("document.documentElement.scrollWidth"))
        if os.getenv("CAPTURE"):
            page.screenshot(path=f"/tmp/hydra{width}.png", full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth") <= width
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
    assert not errors, errors
    print("Browser test passed")
    browser.close()
    server.should_exit = True
    worker.join(5)
