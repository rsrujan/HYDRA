"""Offline landmark search for the Madhapur subset of GHMC's 2016 inventory."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree

from .flood_evidence import MAP

SOURCE = "https://www.ghmc.gov.in/Monsoon_Action/32cyd.pdf"
SITES = Path(__file__).resolve().parents[2] / "data/history/ghmc_sites.csv"


def normalize(value):
    return " ".join(value.casefold().split())


def read_sites(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["serial", "location", "search_terms"]:
            raise ValueError("Unexpected site columns")
        rows = list(reader)
    if sorted(r["serial"] or "" for r in rows) != list(map(str, range(17, 23))):
        raise ValueError("Expected GHMC entries 17 through 22 exactly once")
    for row in rows:
        if None in row or not (row["location"] or "").strip():
            raise ValueError("Invalid site row")
        terms = [normalize(t) for t in (row["search_terms"] or "").split("|")]
        if not all(terms) or len(set(terms)) != len(terms):
            raise ValueError("Empty or duplicate search term")
        row["terms"] = terms
    return rows


def search(sites=SITES, osm=MAP):
    rows = read_sites(sites)
    terms = {term for row in rows for term in row["terms"]}
    hits = defaultdict(set)
    for _, obj in ElementTree.iterparse(osm):
        if obj.tag == "tag":
            continue
        if obj.tag in ("node", "way", "relation"):
            for tag in obj.findall("tag"):
                if tag.get("k") != "name":
                    continue
                name = tag.get("v", "")
                full = normalize(name)
                for term in terms:
                    if f" {term} " in f" {full} ":
                        hits[term].add((obj.tag, obj.attrib["id"], name,
                                        "exact" if full == term else "partial"))
        obj.clear()
    results = []
    for row in rows:
        for term in row["terms"]:
            for kind, oid, name, match in sorted(hits[term]) or [("", "", "", "none")]:
                results.append(dict(serial=row["serial"], location=row["location"],
                                    term=term, match=match, osm_type=kind, osm_id=oid,
                                    osm_name=name, inventory_year=2016, source=SOURCE,
                                    status="review_only"))
    return results


def summary(rows):
    sites = {r["serial"] for r in rows}
    matched = {r["serial"] for r in rows if r["match"] != "none"}
    return dict(sites=len(sites), sites_with_name_hits=len(matched),
                unmatched=sorted(sites - matched), labels_created=0,
                affects_routing=False, source=SOURCE)


def export(rows, path):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    rows = search()
    if args.csv:
        export(rows, args.csv)
    print(json.dumps(summary(rows), indent=2))
