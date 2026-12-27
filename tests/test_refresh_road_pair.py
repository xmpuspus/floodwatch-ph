"""Exercise the workflow entry point with a throwaway Git checkout and local feeds."""
import datetime as dt
import hashlib
import json
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from realtime.current_risk import DISCLAIMER
from scripts import refresh_road_pair as refresh

road = refresh.road
PAIR = (refresh.FLOOD, refresh.META, refresh.ROADS)


def git(data, *args):
    return subprocess.check_output(["git", "-c", "user.name=Fixture", "-c",
                                    "user.email=fixture@localhost", *args], cwd=data)


@pytest.fixture
def data(tmp_path, monkeypatch):
    source = road.DATA
    monkeypatch.setattr(road, "DATA", tmp_path)
    monkeypatch.setattr(road, "HERE", tmp_path / "pipeline")
    monkeypatch.setattr(road, "FLOOD_PATH", tmp_path / refresh.FLOOD)
    monkeypatch.setattr(road, "OUT_PATH", tmp_path / refresh.ROADS)
    monkeypatch.setattr(road, "OSM_CACHE", tmp_path / "cache")
    monkeypatch.setattr(road.time, "sleep", lambda _: None)
    way = {"type": "way", "id": 1, "tags": {"highway": "motorway", "ref": "SLEX"},
           "geometry": [{"lon": 121, "lat": 14.1}, {"lon": 121, "lat": 14.2}]}
    monkeypatch.setattr(road.requests, "post", Mock(return_value=Mock(
        status_code=200, json=lambda: {"elements": [way]})))
    for name in (refresh.FLOOD, refresh.RAIN):
        layer = json.loads((source / name).read_bytes())
        layer["features"] = layer["features"][:1]
        layer["_meta"]["feature_count"] = 1
        (tmp_path / name).write_text(json.dumps(layer))
        if name == refresh.FLOOD:
            (tmp_path / refresh.META).write_text(json.dumps(layer["_meta"]))
    road.run(refresh_osm=True)  # Establish the previously committed fixture.
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "--", *PAIR, refresh.RAIN)
    git(tmp_path, "commit", "-qm", "fixture")
    rain = json.loads((tmp_path / refresh.RAIN).read_bytes())
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    last = now.replace(minute=0, second=0) - dt.timedelta(hours=1)
    rain["_meta"].update(as_of=last.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         generated_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         imerg_complete={"h24": True, "h72": False},
                         imerg_slices={"h24": 48, "h72": 143})
    rain["_meta"]["disclaimer"] = DISCLAIMER.format(as_of=rain["_meta"]["as_of"])
    rain["features"][0]["properties"].update(rain_mm_24h=0, rain_mm_72h=None, context_flag="none")
    (tmp_path / refresh.RAIN).write_text(json.dumps(rain))
    flood = json.loads(road.FLOOD_PATH.read_bytes())
    flood["_meta"]["s1_scene_ids"] = ["different-scene-on-same-date"]
    road.FLOOD_PATH.write_text(json.dumps(flood))
    (tmp_path / refresh.META).write_text(json.dumps(flood["_meta"]))
    return tmp_path


def test_recompute_same_date(data):
    refresh.main()
    roads = json.loads(road.OUT_PATH.read_bytes())
    assert roads["_meta"]["flood_sha256"] == hashlib.sha256(road.FLOOD_PATH.read_bytes()).hexdigest()
    assert roads["features"][0]["properties"]["osm_id"] == 1
    assert git(data, "diff", "--name-only", "--", refresh.ROADS).strip()


def test_outage_preserves_only_new_rain(data, capsys):
    road.requests.post.return_value = Mock(status_code=502)
    runpy.run_path(refresh.__file__, run_name="__main__")
    assert "only IMERG" in capsys.readouterr().out
    assert git(data, "diff", "--name-only").decode().splitlines() == [refresh.RAIN]
    for name in PAIR:
        assert (data / name).read_bytes() == git(data, "show", "HEAD:" + name)


@pytest.mark.parametrize("fault", ["missing-old", "corrupt-old", "wrong-digest",
                                   "bad-sidecar", "bad-rain", "http-403", "bad-response", "io", "write-failure"])
def test_terminal_errors_block(data, fault, monkeypatch):
    road.requests.post.return_value = Mock(status_code=502)
    if fault == "missing-old":
        git(data, "rm", refresh.ROADS)
    elif fault in {"corrupt-old", "wrong-digest"}:
        old = json.loads(road.OUT_PATH.read_bytes())
        old["_meta"]["flood_sha256"] = "incorrect"
        road.OUT_PATH.write_text("{" if fault == "corrupt-old" else json.dumps(old))
        git(data, "add", refresh.ROADS)
    if fault in {"missing-old", "corrupt-old", "wrong-digest"}:
        git(data, "commit", "-qm", "invalid prior artifact")
    elif fault == "bad-sidecar":
        (data / refresh.META).write_text("{}")
    elif fault == "bad-rain":
        rain = json.loads((data / refresh.RAIN).read_bytes())
        rain["features"][0]["properties"]["rain_mm_24h"] = -10
        (data / refresh.RAIN).write_text(json.dumps(rain))
    elif fault == "http-403":
        road.requests.post.return_value = Mock(status_code=403)
    elif fault == "bad-response":
        road.requests.post.return_value = Mock(status_code=200, json=lambda: {"remark": "incomplete"})
    elif fault == "write-failure":
        way = {"type": "way", "id": 2, "tags": {"highway": "trunk"},
               "geometry": [{"lon": 121, "lat": 14}, {"lon": 121, "lat": 14.1}]}
        road.requests.post.return_value = Mock(status_code=200, json=lambda: {"elements": [way]})
        monkeypatch.setattr(road, "OUT_PATH", data)  # A directory cannot accept road-file bytes.
    elif fault == "io":
        road.requests.post.side_effect = OSError("local I/O failure")
    with pytest.raises((ValueError, RuntimeError, OSError, subprocess.CalledProcessError)):
        refresh.main()


def test_terminal_response_after_transient_blocks(data):
    road.requests.post.reset_mock()
    road.requests.post.side_effect = [Mock(status_code=502), Mock(status_code=403)]
    before = road.FLOOD_PATH.read_bytes()
    with pytest.raises(RuntimeError, match="Overpass HTTP 403"):
        refresh.main()
    assert road.requests.post.call_count == 2
    assert road.FLOOD_PATH.read_bytes() == before


def undecodable_response():
    response = road.requests.Response()
    response.status_code = 200
    response._content = b"{"
    return response


def test_decode_failure_recovers_on_next_mirror(data):
    post = road.requests.post
    post.reset_mock()
    post.side_effect = [undecodable_response(), post.return_value]
    refresh.main()
    assert [call.args[0] for call in post.call_args_list] == road.OVERPASS_ENDPOINTS[:2]
    assert json.loads(road.OUT_PATH.read_bytes())["_meta"]["flood_sha256"] == hashlib.sha256(
        road.FLOOD_PATH.read_bytes()).hexdigest()


@pytest.mark.parametrize("payload", [
    {"remark": "partial", "elements": [{}]},
    {"elements": {}},
    {"elements": [{"type": "way", "geometry": []}]},
])
def test_decoded_invalid_payload_after_decode_failure_blocks(data, payload):
    post = road.requests.post
    post.reset_mock()
    post.side_effect = [undecodable_response(), Mock(status_code=200, json=lambda: payload)]
    before = road.FLOOD_PATH.read_bytes()
    with pytest.raises(ValueError):
        refresh.main()
    assert post.call_count == 2
    assert road.FLOOD_PATH.read_bytes() == before


def test_outage_preserves_published_pair(data, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "site/public/data"
    baseline = {name: (source / name).read_bytes() for name in PAIR}
    for name, raw in baseline.items():
        (data / name).write_bytes(raw)
    git(data, "add", "--", *PAIR)
    git(data, "commit", "-qm", "published pair")
    changed = json.loads(baseline[refresh.FLOOD])
    changed["_meta"]["s1_scene_ids"] = ["different-same-date-fixture"]
    road.FLOOD_PATH.write_text(json.dumps(changed))
    (data / refresh.META).write_text(json.dumps(changed["_meta"]))
    rain = (data / refresh.RAIN).read_bytes()
    post = road.requests.post
    post.reset_mock()
    post.side_effect = [Mock(status_code=502)] + [undecodable_response() for _ in range(3)]
    monkeypatch.delitem(sys.modules, refresh.__name__)
    runpy.run_module(refresh.__name__, run_name="__main__")
    assert post.call_count == 4
    assert (data / refresh.RAIN).read_bytes() == rain
    refresh.validate_rain(data)
    assert git(data, "diff", "--name-only").decode().splitlines() == [refresh.RAIN]
    assert all((data / name).read_bytes() == raw for name, raw in baseline.items())

@pytest.mark.parametrize(("field", "value"), [
    ("rain_mm_24h", True), ("rain_mm_24h", -1), ("rain_mm_24h", float("nan")),
    ("rain_mm_24h", float("inf")), ("rain_mm_72h", 0), ("context_flag", "red"),
    ("prone_score", True), ("prone_score", 2),
])
def test_invalid_partial_sample(data, field, value):
    path = data / refresh.RAIN
    artifact = json.loads(path.read_bytes())
    artifact["features"][0]["properties"][field] = value
    path.write_text(json.dumps(artifact))
    with pytest.raises(ValueError):
        refresh.validate_rain(data)


@pytest.mark.parametrize(("field", "value"), [
    ("imerg_slices", {"h24": 47, "h72": 143}),
    ("imerg_slices", {"h24": 49, "h72": 145}),
    ("imerg_slices", {"h24": 48, "h72": 12}),
    ("imerg_complete", {"h24": False, "h72": False}),
    ("imerg_complete", {"h24": 1, "h72": False}),
    ("as_of", "2000-01-01T00:00:00Z"), ("as_of", "2099-01-01T00:00:00Z"),
    ("as_of", "invalid"), ("generated_at", "2000-01-01"),
    ("generated_at", "2099-01-01T00:00:00Z"), ("feature_count", True),
])
def test_invalid_partial_metadata(data, field, value):
    path = data / refresh.RAIN
    artifact = json.loads(path.read_bytes())
    artifact["_meta"][field] = value
    path.write_text(json.dumps(artifact))
    with pytest.raises(ValueError):
        refresh.validate_rain(data)


def test_null_short_window(data):
    path = data / refresh.RAIN
    artifact = json.loads(path.read_bytes())
    artifact["_meta"].update(imerg_complete={"h24": True, "h72": True},
                             imerg_slices={"h24": 48, "h72": 144})
    props = artifact["features"][0]["properties"]
    props.update(rain_mm_24h=None, rain_mm_72h=0, context_flag=None)
    path.write_text(json.dumps(artifact))
    refresh.validate_rain(data)
    props["rain_mm_72h"] = None
    path.write_text(json.dumps(artifact))
    with pytest.raises(ValueError, match="No usable"):
        refresh.validate_rain(data)


@pytest.mark.parametrize("fault", ["missing-band", "missing-coverage", "geometry", "malformed"])
def test_invalid_partial_payload(data, fault):
    path = data / refresh.RAIN
    artifact = json.loads(path.read_bytes())
    if fault == "missing-band":
        del artifact["features"][0]["properties"]["context_flag"]
    elif fault == "missing-coverage":
        del artifact["_meta"]["imerg_complete"]
    elif fault == "geometry":
        artifact["features"][0]["geometry"]["coordinates"] = [True, 15]
    path.write_text("{" if fault == "malformed" else json.dumps(artifact))
    with pytest.raises((ValueError, KeyError)):
        refresh.validate_rain(data)
