import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import airspace  # noqa: E402
from detect import coverage  # noqa: E402


def test_fir_of_known_places():
    places = {
        (28.56, 77.10): "VIDF",  # Delhi
        (19.09, 72.87): "VABF",  # Mumbai
        (22.65, 88.45): "VECF",  # Kolkata
        (12.99, 80.17): "VOMF",  # Chennai
        (26.11, 91.59): "VECF",  # Guwahati (Kolkata FIR)
        (31.52, 74.40): "OPLR",  # Lahore
        (21.998, 96.062): "VYYF",  # Mandalay
        (23.84, 90.40): "VGFR",  # Dhaka
    }
    lat = [k[0] for k in places]
    lon = [k[1] for k in places]
    assert list(airspace.fir_of(lat, lon)) == list(places.values())


def test_side_marks_border_and_handles_nan():
    s = airspace.side([28.56, 31.944, 21.998], [77.10, 74.798, 96.062])
    assert list(s) == ["india", "border", "outside"]
    assert airspace.fir_of([np.nan], [77.0])[0] == ""


def _cov(days, cell, hours, aircraft):
    rows = []
    for d in days:
        for h in hours:
            rows.append(
                {
                    "hour": pd.Timestamp(f"{d} {h:02d}:00", tz="UTC"),
                    "cell_lat": cell[0],
                    "cell_lon": cell[1],
                    "aircraft": aircraft(d, h),
                }
            )
    return pd.DataFrame(rows)


def test_cell_day_observed_unknown_sparse():
    days = [f"2025-01-{i:02d}" for i in range(1, 7)]
    busy = (28.5, 77.0)  # 10 aircraft every hour, except day 6 where the receiver is down
    quiet = (20.0, 80.0)  # one aircraft an hour: never enough to rate
    cov = pd.concat(
        [
            _cov(days[:5], busy, range(24), lambda d, h: 10),
            _cov(days[5:], busy, range(2), lambda d, h: 10),
            _cov(days, quiet, range(6), lambda d, h: 1),
        ]
    )
    ref = coverage.reference(cov)
    cd = coverage.cell_days(cov, ref)
    b = cd[(cd.cell_lat == 28.5)].set_index(cd[(cd.cell_lat == 28.5)]["day"].astype(str))["status"]
    assert (b.loc[days[:5]] == "observed").all()
    assert b.loc[days[5]] == "unknown"  # 2 of 24 hours seen
    assert (cd[cd.cell_lat == 20.0]["status"] == "sparse").all()
    site = coverage.site_days(cd, 28.75, 77.25, radius_km=50)
    assert site.set_index(site["day"].astype(str))["observed"].to_dict() == {d: d != days[5] for d in days}


def test_busy_hour_cannot_make_up_for_missing_hours():
    days = [f"2025-02-{i:02d}" for i in range(1, 5)]
    cov = pd.concat(
        [
            _cov(days[:3], (10.0, 76.0), range(24), lambda d, h: 4),
            _cov(days[3:], (10.0, 76.0), range(1), lambda d, h: 500),  # one huge hour
        ]
    )
    cd = coverage.cell_days(cov, coverage.reference(cov))
    last = cd[cd["day"].astype(str) == days[3]].iloc[0]
    assert last["completeness"] < 0.1 and last["status"] == "unknown"
