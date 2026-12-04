"""Finish a refresh in the CI checkout. Only the following gate may authorize publication."""
import hashlib
import json
import math
import subprocess

from shapely.geometry import shape

from pipeline import road_exposure as road
from realtime.current_risk import WINDOW_H24, WINDOW_H72, _band
from scripts import gate_realtime as gate

FLOOD = "flood_latest.geojson"
META = "flood_latest_meta.json"
ROADS = "road_flood_exposure.geojson"
RAIN = "current_risk.geojson"
# Reviewed, previously published pair from bcb6002, before roads recorded a digest.
LEGACY_PAIR = (
    "ca2439909ab78ce6c7530ba335e05c29b63629891d4bbb58cda3abc0e0166da6",
    "53f361079073e4386393fa9f2087b15cff2e7b9e50f7d49104cc9c661c531f87",
)


def validate_flood(data):
    report = gate.Report()
    gate.gate_flood(data / FLOOD, report, 20, False)
    flood = json.loads((data / FLOOD).read_bytes())
    if report.fail or flood["_meta"] != json.loads((data / META).read_bytes()):
        raise ValueError("Invalid Sentinel layer or inconsistent sidecar")
    for feature in flood["features"]:
        geom = shape(feature["geometry"])
        if geom.geom_type not in {"Polygon", "MultiPolygon"} or geom.is_empty:
            raise ValueError("Invalid Sentinel polygon")
    return flood["_meta"]


def validate_pair(data, *, legacy):
    meta = validate_flood(data)
    report = gate.Report()
    gate.gate_roads(data / ROADS, report)
    raw = (data / ROADS).read_bytes()
    artifact = json.loads(raw)
    roads = artifact["_meta"]
    exposures = {"near", "clear", "flooded"} if meta["scan_status"] == "ok" else {"unknown"}
    counts = {}
    for feature in artifact["features"]:
        geom = shape(feature["geometry"])
        if (geom.geom_type not in {"LineString", "MultiLineString"} or geom.is_empty
                or feature["properties"]["exposure"] not in exposures):
            raise ValueError("Invalid road geometry or exposure")
        props = feature["properties"]
        _, corridor, _ = road._classify(props["ref"], props["road_name"])
        if corridor:
            totals = counts.setdefault(corridor, dict.fromkeys(("near", "clear", "flooded", "unknown"), 0))
            totals[props["exposure"]] += 1
    summary = roads["expressway_summary"]
    if set(summary) != set(counts) or any(summary[name][key] != count
            for name, totals in counts.items() for key, count in totals.items()):
        raise ValueError("Road summary disagrees with monitored segments")
    if roads["observed_not_forecast"] is not True:
        raise ValueError("Invalid road observation metadata")
    digest = hashlib.sha256((data / FLOOD).read_bytes()).hexdigest()
    matched = roads.get("flood_sha256") == digest
    if legacy and "flood_sha256" not in roads:
        matched = (digest, hashlib.sha256(raw).hexdigest()) == LEGACY_PAIR
    if (report.fail or not matched or roads["as_of"] != meta["as_of"]
            or roads["scan_status"] != meta["scan_status"]):
        raise ValueError("Invalid road layer or Sentinel provenance mismatch")
    return meta["as_of"]


def validate_rain(data):
    report = gate.Report()
    gate.gate_risk(data / RAIN, report, 24, True)
    rain = json.loads((data / RAIN).read_bytes())
    if report.fail or rain["_meta"]["scan_status"] != "ok":
        raise ValueError("Rainfall-only refresh requires a fresh valid IMERG observation")
    meta = rain["_meta"]
    if (gate._parse_as_of(meta["as_of"]) > gate._now()
            or meta["windows"] != {"h24": WINDOW_H24, "h72": WINDOW_H72}
            or meta["imerg_slices"]["h24"] < 24 or meta["imerg_slices"]["h72"] < 72):
        raise ValueError("Invalid IMERG observation time or accumulation windows")
    for feature in rain["features"]:
        geom = shape(feature["geometry"])
        props = feature["properties"]
        values = (props["rain_mm_24h"], props["rain_mm_72h"])
        if (feature.get("type") != "Feature" or geom.geom_type != "Point" or geom.is_empty or not geom.is_valid
                or any(type(x) not in (float, int) or not math.isfinite(x) or x < 0 for x in values)
                or not (-180 <= geom.x <= 180 and -90 <= geom.y <= 90)
                or not 0 <= props["prone_score"] <= 1
                or props["context_flag"] != _band(values[0])):
            raise ValueError("Invalid IMERG sample")


def main():
    data = road.DATA
    validate_flood(data)  # Do not hide broken new input by restoring the old layer.
    try:
        road.run(refresh_osm=True)
    except road.OverpassUnavailable as exc:
        validate_rain(data)
        # Restore from the immutable checkout commit, never from a previous run's cache.
        paths = [data / name for name in (FLOOD, META, ROADS)]
        subprocess.run(["git", "restore", "--source=HEAD", "--worktree", "--", *paths],
                       cwd=data, check=True)
        retained = validate_pair(data, legacy=True)
        print(f"::warning::{exc}. Retaining committed Sentinel and road observations (as_of={retained}); "
              "only IMERG is eligible to advance after the full gate.")
    else:
        validate_pair(data, legacy=False)


if __name__ == "__main__":
    main()
