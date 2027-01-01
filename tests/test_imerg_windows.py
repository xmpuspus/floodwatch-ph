"""Offline IMERG fixtures. Each synthetic image has one rate per pixel."""
from contextlib import redirect_stderr, redirect_stdout
import datetime as dt
import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from realtime import current_risk as exporter
from realtime import fetch_gpm as gpm
from scripts import gate_realtime as gate

END = dt.datetime(2026, 12, 25, 3, 30, tzinfo=dt.timezone.utc)
STEP = dt.timedelta(minutes=30)


class Image:
    def __init__(self, pixels):
        self.pixels = pixels

    def multiply(self, k):
        return Image([x * k for x in self.pixels])

    def eq(self, k):
        return Image([x == k for x in self.pixels])

    def updateMask(self, mask):
        return Image([None] * len(self.pixels)) if mask == 0 else Image([
            x if valid else None for x, valid in zip(self.pixels, mask.pixels)])

    def rename(self, name):
        self.name = name
        return self

    def addBands(self, other):
        self.other = other
        return self

    def reduceRegions(self, **kwargs):
        rows = []
        for first, second in zip(self.pixels, self.other.pixels):
            props = {"prone_score": 1}
            for key, value in [(self.name, first), (self.other.name, second)]:
                if value is not None:
                    props[key] = value
            rows.append({"geometry": {"type": "Point", "coordinates": [121.103, 14.638]},
                         "properties": props})
        return SimpleNamespace(getInfo=lambda: {"features": rows})

    def clip(self, aoi):
        return self


class Collection:
    def __init__(self, rows):
        self.rows = rows

    def filterBounds(self, aoi):
        return self

    def filterDate(self, start, end):
        return Collection([(t, r) for t, r in self.rows
                           if dt.datetime.fromisoformat(start) <= t < dt.datetime.fromisoformat(end)])

    def select(self, band):
        assert band == "precipitation"
        return self

    def size(self):
        return SimpleNamespace(getInfo=lambda: len(self.rows))

    def aggregate_array(self, key):
        assert key == "system:time_start"
        return SimpleNamespace(getInfo=lambda: [int(t.timestamp()*1000) for t, _ in self.rows])

    def sum(self):
        return Image([sum(x for x in pixel if x is not None) for pixel in zip(*(r for _, r in self.rows))])

    def count(self):
        return Image([sum(x is not None for x in pixel) for pixel in zip(*(r for _, r in self.rows))])


def accumulate(rows, hours):
    ee = SimpleNamespace(ImageCollection=lambda _: Collection(rows))
    return gpm.accumulation_image(ee, None, END, hours)


class WindowTests(unittest.TestCase):
    def test_window_diagnostics(self):
        for hours in (24, 72):
            n = 2 * hours
            for case, missing, duplicates, unexpected in (
                ("valid", 0, 0, 0), ("gap", 1, 0, 0), ("duplicate", 1, 1, 0),
                ("off_grid", 1, 0, 1), ("repeated_off_grid", 2, 1, 1),
                ("unaligned", 0, 0, 0),
            ):
                with self.subTest(hours=hours, case=case):
                    end = END + (dt.timedelta(minutes=1) if case == "unaligned" else dt.timedelta())
                    rows = [(end - i * STEP, [0]) for i in range(n)]
                    if case == "gap":
                        rows.pop()
                    elif case == "duplicate":
                        rows[-1] = rows[-2]
                    elif case in ("off_grid", "repeated_off_grid"):
                        rows[-1] = (rows[-1][0] + dt.timedelta(minutes=1), [0])
                        if case == "repeated_off_grid":
                            rows[-2] = rows[-1]
                    ee = SimpleNamespace(ImageCollection=lambda _: Collection(rows))
                    stderr, stdout = io.StringIO(), io.StringIO()
                    with redirect_stderr(stderr), redirect_stdout(stdout):
                        image, count = gpm.accumulation_image(ee, None, end, hours)
                    self.assertEqual(stdout.getvalue(), "")
                    self.assertEqual(count, len(rows))
                    if case == "valid":
                        self.assertEqual(image.pixels, [0])
                        self.assertEqual(stderr.getvalue(), "")
                    else:
                        self.assertIsNone(image)
                        self.assertEqual(stderr.getvalue(),
                            f"IMERG {hours}h rejected: expected={n} actual={count} "
                            f"missing={missing} duplicates={duplicates} unexpected={unexpected} "
                            f"unaligned_end={int(case == 'unaligned')}\n")

    def check_complete_window(self, hours):
        # as_of names the START of the final available half-hour slice.
        rows = [(END-i*STEP, [1, 0, 1, 0]) for i in range(2*hours+1)]
        rows[0][1][3] = 6
        rows[-1][1][3] = 100
        rows[1][1][2] = None
        image, count = accumulate(rows, hours)
        assert (count, image.pixels) == (2*hours, [hours, 0, None, 3])


    def check_incomplete_window(self, defect):
        rows = [(END-i*STEP, [1]) for i in range(48)]
        if defect == "missing":
            rows.pop()
        elif defect == "duplicate":
            rows[-1] = rows[-2]
        else:
            rows[-1] = (rows[-1][0]+dt.timedelta(minutes=1), [1])
        assert accumulate(rows, 24)[0] is None


    def test_export_and_gate(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tmp_path = Path(tmp.name)
        def set_attr(obj, key, value):
            patcher = patch.object(obj, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        ee = Mock()
        rows = [(END-i*STEP, [0, 1, 0, 2]) for i in range(144)]
        rows[80][1][0] = None  # 24 h valid zero, 72 h missing at this pixel
        rows[0][1][1] = None   # both windows missing here
        ee.ImageCollection.side_effect = lambda _: Collection(rows)
        set_attr(exporter, "OUT_GEOJSON", tmp_path/"rain.json")
        set_attr(exporter, "init_ee_retry", lambda: ee)
        set_attr(exporter, "latest_imerg_time", lambda *_: (END, int(END.timestamp()*1000)))
        set_attr(exporter, "_load_prone_points_in_aoi", lambda _: (Mock(), 4))
        exporter.build()
        data = json.loads(exporter.OUT_GEOJSON.read_text())
        def values(data):
            return [(p["rain_mm_24h"], p["rain_mm_72h"], p["context_flag"])
                    for f in data["features"] for p in [f["properties"]]]
        assert values(data) == [(0, None, "none"), (None, None, None),
                                (0, 0, "none"), (48, 144, "yellow")]
        set_attr(gate, "_now", lambda: END+STEP)
        report = gate.Report()
        gate.gate_risk(exporter.OUT_GEOJSON, report, 24, True)
        assert not report.fail

        # Remove one old interval: all long totals disappear, short totals survive.
        rows.pop()
        exporter.build()
        partial = json.loads(exporter.OUT_GEOJSON.read_text())
        assert partial["_meta"]["scan_status"] == "ok"
        assert partial["_meta"]["imerg_complete"] == {"h24": True, "h72": False}
        assert partial["_meta"]["imerg_slices"] == {"h24": 48, "h72": 143}
        assert values(partial)[3] == (48, None, "yellow")
        # Remove a recent interval too. The release gate requires an empty layer.
        rows.pop(1)
        exporter.build()
        empty = json.loads(exporter.OUT_GEOJSON.read_text())
        assert empty["_meta"]["scan_status"] == "low_confidence"
        assert empty["features"] == []
        gate.gate_risk(exporter.OUT_GEOJSON, report, 24, True)
        assert not report.fail
        empty["features"] = data["features"]
        exporter.OUT_GEOJSON.write_text(json.dumps(empty))
        gate.gate_risk(exporter.OUT_GEOJSON, report, 24, True)
        assert report.fail

    def test_windows(self):
        for hours in [24, 72]:
            with self.subTest(hours=hours):
                self.check_complete_window(hours)
        for defect in ["missing", "duplicate", "off-grid"]:
            with self.subTest(defect=defect):
                self.check_incomplete_window(defect)
