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
    page.goto(f"http://127.0.0.1:{port}/")
    page.wait_for_selector(".leaflet-roads-pane path")

    def click(name):
        page.click("#" + name)

    click("calculate-btn")
    page.wait_for_selector("#results:not(.hidden)")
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
