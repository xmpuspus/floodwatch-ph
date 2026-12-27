"""Isolate the scheduled refresh's two rainfall policies from road geometry and HTTP."""
import contextlib
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from realtime import current_risk as producer
from scripts import refresh_road_pair as refresh


class RainPolicyTests(unittest.TestCase):
    now = dt.datetime(2026, 12, 27, 0, 0, tzinfo=dt.timezone.utc)

    def replay(self, outage, stamp, totals=(1, 2)):
        meta = {
            "as_of": stamp, "generated_at": "2026-12-26T23:59:00Z",
            "source": "NASA GPM IMERG V07", "aoi": {"bbox": producer.AOI_BBOX},
            "scan_status": "ok", "feature_count": 1, "windows": {"h24": 24, "h72": 72},
            "imerg_slices": {"h24": 48, "h72": 144}, "imerg_complete": {"h24": True, "h72": True},
            "disclaimer": producer.DISCLAIMER.format(as_of=stamp),
            "context_bands": producer.CONTEXT_BANDS, "band_definition_source": producer.BAND_DEFINITION_SOURCE,
        }
        short, long = totals
        feature = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [121, 15]},
                   "properties": {"rain_mm_24h": short, "rain_mm_72h": long, "prone_score": 1,
                                  "context_flag": producer._band(short) if short is not None else None}}
        layer = {"type": "FeatureCollection", "_meta": meta, "features": [feature]}
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            data = Path(tmp)
            (data / refresh.RAIN).write_text(json.dumps(layer))
            stack.enter_context(patch.object(refresh.road, "DATA", data))
            stack.enter_context(patch.object(refresh.gate, "_now", return_value=self.now))
            stack.enter_context(patch.object(refresh, "validate_flood"))
            stack.enter_context(patch.object(refresh, "validate_pair"))
            stack.enter_context(patch.object(refresh.road, "run", side_effect=(
                refresh.road.OverpassUnavailable("offline fixture") if outage else None)))
            restore = stack.enter_context(patch.object(refresh.subprocess, "run"))
            output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            try:
                refresh.main()
            finally:
                if outage:
                    # Every outage fixture in this suite must fail before restore.
                    restore.assert_not_called()
            self.assertEqual(json.loads((data / refresh.RAIN).read_bytes()), layer)
            return output.getvalue()

    def test_stale_observation(self):
        stamp = "2026-12-25T06:00:00Z"
        self.assertIn("[WARN] current_risk.geojson as_of within 24h", self.replay(False, stamp))
        with self.assertRaises(ValueError):
            self.replay(True, stamp)

    def test_malformed_future_and_inverted(self):
        for outage in (False, True):
            for stamp, totals in [("bad", (1, 2)), ("2026-12-28T00:00:00Z", (1, 2)),
                                  ("2026-12-26T22:00:00Z", (2, 1))]:
                with self.subTest(outage=outage, stamp=stamp), self.assertRaises(ValueError):
                    self.replay(outage, stamp, totals)

    def test_equal_and_independently_missing(self):
        for totals in [(0, 0), (1, None), (None, 1)]:
            with self.subTest(totals=totals):
                self.replay(False, "2026-12-26T22:00:00Z", totals)
