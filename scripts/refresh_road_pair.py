"""Finish a refresh in the CI checkout. Only the following gate may authorize publication."""
import datetime as dt
import hashlib
import json
import math
import subprocess

from shapely.geometry import shape

from pipeline import road_exposure as road
from realtime.current_risk import (AOI_BBOX, BAND_DEFINITION_SOURCE, CONTEXT_BANDS, DISCLAIMER,
                                   WINDOW_H24, WINDOW_H72, _band)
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


def _rain_time(raw):
    # Newly generated artifacts use the exporter’s exact UTC seconds format.
    value = dt.datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ")
    if value.strftime("%Y-%m-%dT%H:%M:%SZ") != raw:
        raise ValueError("Invalid IMERG UTC timestamp")
    return value.replace(tzinfo=dt.timezone.utc)


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def validate_rain(data, *, rainfall_only=True):
    report = gate.Report()
    gate.gate_risk(data / RAIN, report, 24, strict_stale=rainfall_only)
    rain = json.loads((data / RAIN).read_bytes())
    if report.fail:
        raise ValueError("Invalid regenerated rainfall layer")
    meta = rain["_meta"]
    if meta["scan_status"] != "ok":
        if not rainfall_only:  # gate_risk already checked honest-empty status and feature count.
            return
        raise ValueError("Rainfall-only refresh requires a usable observation")

    as_of = _rain_time(meta["as_of"])
    generated = _rain_time(meta["generated_at"])
    if (not as_of + dt.timedelta(minutes=30) <= generated <= gate._now()
            or as_of.minute not in (0, 30) or as_of.second
            or meta["disclaimer"] != DISCLAIMER.format(as_of=meta["as_of"])
            or meta["context_bands"] != CONTEXT_BANDS
            or meta["band_definition_source"] != BAND_DEFINITION_SOURCE
            or meta["source"] != "NASA GPM IMERG V07"
            or meta["aoi"]["bbox"] != AOI_BBOX or type(meta["feature_count"]) is not int
            or meta["windows"] != {"h24": WINDOW_H24, "h72": WINDOW_H72}):
        raise ValueError("Invalid IMERG observation metadata")

    complete = meta["imerg_complete"]
    counts = meta["imerg_slices"]
    keys = {"h24", "h72"}
    if set(complete) != keys or set(counts) != keys:
        raise ValueError("Missing IMERG coverage metadata")
    for key, hours in meta["windows"].items():
        if (type(hours) is not int or type(complete[key]) is not bool
                or type(counts[key]) is not int or counts[key] < 0
                or (complete[key] and counts[key] != 2 * hours)):
            raise ValueError("Invalid IMERG window coverage")
    if counts["h24"] > counts["h72"] or (complete["h72"] and not complete["h24"]):
        raise ValueError("Inconsistent nested IMERG windows")

    usable = False
    west, south, east, north = AOI_BBOX
    for feature in rain["features"]:
        geom = feature["geometry"]
        coords = geom["coordinates"]
        if (feature["type"] != "Feature" or geom["type"] != "Point"
                or not isinstance(coords, list) or len(coords) != 2
                or not all(_number(v) for v in coords)
                or not (west <= coords[0] <= east and south <= coords[1] <= north)):
            raise ValueError("Invalid IMERG sample geometry")
        props = feature["properties"]
        for key, field in (("h24", "rain_mm_24h"), ("h72", "rain_mm_72h")):
            value = props[field]
            if value is not None:
                if not complete[key] or not _number(value) or value < 0:
                    raise ValueError("Invalid IMERG accumulation")
                usable = True
        mm24, mm72 = props["rain_mm_24h"], props["rain_mm_72h"]
        if mm24 is not None and mm72 is not None and mm72 < mm24:
            raise ValueError("72-hour IMERG accumulation is below its nested 24-hour total")
        if (not _number(props["prone_score"]) or not 0 <= props["prone_score"] <= 1
                or props["context_flag"] != (_band(mm24) if mm24 is not None else None)):
            raise ValueError("Invalid IMERG sample properties")
    if not usable:
        raise ValueError("No usable IMERG measurements")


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
        validate_rain(data, rainfall_only=False)


if __name__ == "__main__":
    main()
