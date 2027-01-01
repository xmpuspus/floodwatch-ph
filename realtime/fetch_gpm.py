"""GPM IMERG rolling rainfall accumulation over the FloodWatch AOI.

Collection: NASA/GPM_L3/IMERG_V07 (~30-min cadence, V07 band is
``precipitation`` in mm/hr; the older ``precipitationCal`` name is V06 only).
Accumulation over a window = sum(precipitation mm/hr) * 0.5 h per 30-min slice.

Nothing here is a forecast. It reports rainfall that has already fallen, as of
the latest available IMERG timestamp (IMERG late/final runs lag ~a few hours
to ~1 day).
"""

from __future__ import annotations

import datetime as _dt
import sys

# Greater Metro Manila + Central Luzon, the SLEX/NLEX expressway corridor band:
# NCR, Bulacan, Pampanga, Rizal, Laguna, Cavite, Bataan.
# [west_lon, south_lat, east_lon, north_lat]
AOI_BBOX = [119.7, 13.9, 121.6, 15.6]

IMERG_COLLECTION = "NASA/GPM_L3/IMERG_V07"
IMERG_BAND = "precipitation"  # mm/hr (V07)
IMERG_SLICE_HOURS = 0.5  # 30-minute cadence


def aoi_geometry(ee):
    """ee.Geometry rectangle for the expressway-corridor AOI."""
    return ee.Geometry.Rectangle(AOI_BBOX)


def latest_imerg_time(ee, aoi):
    """Return (datetime UTC, epoch_ms) of the most recent IMERG image over AOI.

    Raises LookupError if the collection is empty over the AOI.
    """
    col = (
        ee.ImageCollection(IMERG_COLLECTION)
        .filterBounds(aoi)
        .sort("system:time_start", False)
    )
    n = col.size().getInfo()
    if not n:
        raise LookupError("IMERG_V07 returned no images over AOI")
    ms = col.first().get("system:time_start").getInfo()
    return _dt.datetime.fromtimestamp(ms / 1000, tz=_dt.timezone.utc), ms


def accumulation_image(ee, aoi, end_dt, hours):
    """Return (mm image or None, slice count) for the latest full window.

    end_dt is the published as_of: the UTC start of the last available
    half-hour interval. Include that interval, so the exclusive right edge
    is as_of + 30 minutes. Generation time never enters this calculation.
    """
    step = _dt.timedelta(minutes=30)
    stop = end_dt + step
    start = stop - _dt.timedelta(hours=hours)
    expected = 2 * hours
    col = (ee.ImageCollection(IMERG_COLLECTION).filterBounds(aoi)
           .filterDate(start.isoformat(), stop.isoformat()).select(IMERG_BAND))
    times = col.aggregate_array("system:time_start").getInfo()
    first_ms = int(start.timestamp() * 1000)
    step_ms = 1800000
    slots = range(first_ms, first_ms + expected * step_ms, step_ms)
    if first_ms % step_ms or sorted(times) != list(slots):
        observed = set(times)
        required = set(slots)
        # Count repeated images separately from distinct unexpected positions.
        print(
            f"IMERG {hours}h rejected: expected={expected} actual={len(times)} "
            f"missing={len(required - observed)} duplicates={len(times) - len(observed)} "
            f"unexpected={len(observed - required)} unaligned_end={int(bool(first_ms % step_ms))}",
            file=sys.stderr,
        )
        return None, len(times)
    total = col.sum().multiply(IMERG_SLICE_HOURS)
    return total.updateMask(col.count().eq(expected)).rename("mm").clip(aoi), len(times)
