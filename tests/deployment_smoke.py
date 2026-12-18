"""Smoke test for the local read-only Docker profile. No external dependencies."""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check(path, payload=None, status=200):
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request("http://127.0.0.1:8001" + path, data=body,
                  headers={"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=90)
    except HTTPError as error:
        response = error
    with response:
        if response.status != status or not response.headers.get("X-Request-ID"):
            raise RuntimeError(f"Unexpected status or missing request ID for {path}: {response.status}")
        return response.read()


def main():
    health = json.loads(check("/health"))
    if health["report_writes"] or not health["road_network_loaded"]:
        raise RuntimeError("Expected a read-only demo with a loaded graph")
    if b"route-comparison.js" not in check("/"):
        raise RuntimeError("Dashboard unavailable")
    check("/route-comparison.js")
    check("/openapi.json", status=404)
    trip = dict(start_latitude=17.4483, start_longitude=78.3915,
                destination_latitude=17.455, destination_longitude=78.4)
    check("/routes", trip)
    result = json.loads(check("/routes/environmental", dict(trip, factor=5)))
    if set(result["routes"]) != {"shortest", "risk_aware", "environmental"}:
        raise RuntimeError("Three-route comparison failed")
    check("/hazards", dict(latitude=17.45, longitude=78.39, severity=0.5), 403)
    print("HYDRA deployment smoke test passed")


if __name__ == "__main__":
    main()
