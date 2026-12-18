"""Local, disposable cache for static directed road scores."""
import argparse
import csv
import hashlib
import json
import os
import tempfile
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from . import segment_features as features
from . import segment_scores as scores
from .flood_risk_engine import GRAPH_FILE

DEFAULT_DIR = Path.home() / ".hydra" / "cache"
NAME = "segment-scores-v1.json"
MODULES = ("segment_cache", "segment_features", "segment_scores", "environmental_assessment",
           "hotspot_proximity", "ghmc_sites", "water_proximity", "flood_risk_engine")


def fingerprint():
    paths = [GRAPH_FILE, features.water.OSM, features.sites.SITES, features.sites.REVIEWS]
    paths.extend(Path(__file__).with_name(name + ".py") for name in MODULES)
    inputs = [NAME, scores.DECAY_M]
    for path in paths:
        with path.open("rb") as stream:
            inputs.append(hashlib.file_digest(stream, "sha256").hexdigest())
    inputs.extend(version(pkg) for pkg in ("osmnx", "shapely", "pyproj", "networkx", "geopandas"))
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()


def build():
    router = features.Router(features.load_graph())
    layers = features.build_indexes(features.water.extract_water(), features.sites.reviewed())
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "edges.csv"
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=scores.FIELDS)
            writer.writeheader()
            writer.writerows(features.extract(router, layers))
        return scores.score_csv(path)


def load(directory=DEFAULT_DIR, *, refresh=False):
    """Return (rows, status). Use only a private directory for this trusted local cache."""
    path = Path(directory) / NAME
    key = fingerprint()
    status = "refresh" if refresh else "miss"
    if not refresh:
        try:
            record = json.loads(path.read_bytes())
            if not isinstance(record, dict) or record.get("key") != key:
                status = "stale"
            else:
                body = record.get("body")
                if isinstance(body, str) and hashlib.sha256(body.encode()).hexdigest() == record.get("sha256"):
                    rows = json.loads(body)
                    if isinstance(rows, list) and rows:
                        return rows, "hit"
                status = "corrupt"
        except FileNotFoundError:
            pass
        except (ValueError, RecursionError):
            status = "corrupt"
    rows = build()
    if not rows or fingerprint() != key:
        raise ValueError("Empty result or sources changed during build. Retry.")
    body = json.dumps(rows, separators=(",", ":"), allow_nan=False)
    record = dict(key=key, body=body, sha256=hashlib.sha256(body.encode()).hexdigest())
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        temp.write_text(json.dumps(record), encoding="utf-8")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return rows, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    start = perf_counter()
    try:
        rows, status = load(args.cache_dir, refresh=args.refresh)
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(cache=status, directed_segments=len(rows),
                          elapsed_seconds=round(perf_counter() - start, 4),
                          scored={k: sum(r[f"{k}_proximity"] is not None for r in rows)
                                  for k in features.KINDS},
                          source=features.water.SOURCE, experimental=True, affects_routing=False),
                     indent=2))


if __name__ == "__main__":
    main()
