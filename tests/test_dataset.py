import datetime as dt

import numpy as np
import pandas as pd
import pytest

from atlas.build import drop_events
from dataset.build import keep_order, label, pseudonyms
from dataset.docs import FILES
from dataset.monthly import changed, last_month_end, missing_days


def test_pseudonyms_are_consistent_within_a_day_and_unrelated_across_days():
    hexes = pd.Series([f"a{i % 50}" for i in range(400)])
    days = pd.Series(["d1"] * 200 + ["d2"] * 200)
    ids = pseudonyms(hexes, days, np.random.default_rng(1))
    a, b = (ids[days == d].groupby(hexes[days == d]).agg(["nunique", "first"]) for d in ("d1", "d2"))
    assert (a["nunique"] == 1).all() and a["first"].nunique() == 50
    assert (a["first"] == b["first"]).mean() < 0.2


def test_label_marks_only_the_moved_aircraft():
    ts = pd.date_range("2025-11-02 12:00", periods=20, freq="60s", tz="UTC")
    far, at = [28.0] * 10 + [29.1] * 10, [77.6] * 20
    p = pd.concat(
        [
            pd.DataFrame({"hex": "aaa", "ts": ts, "lat": far, "lon": at, "gs": [400.0] * 10 + [97.0] * 10}),
            pd.DataFrame({"hex": "bbb", "ts": ts, "lat": 29.1, "lon": 77.6, "gs": 97.0}),
        ],
        ignore_index=True,
    )
    p["t"] = (p["ts"] - ts[0]).dt.total_seconds()
    ph = pd.DataFrame(
        {
            "false_position_id": [7],
            "lat": [29.1],
            "lon": [77.6],
            "start": [ts[10]],
            "end": [ts[-1]],
            "hexes": ["aaa,ccc"],
        }
    )
    out = label(p, ph)
    assert (out[:10] == -1).all() and (out[10:20] == 7).all() and (out[20:] == -1).all()


def test_excluded_positions_take_their_events_with_them():
    ev = pd.DataFrame(
        {"day": ["d", "d", "d"], "phantom_lat": [17.1, 18.0, np.nan], "phantom_lon": [78.1, 78.0, np.nan]}
    )
    bad = pd.DataFrame({"day": ["d"], "lat": [17.1], "lon": [78.1]})
    assert len(drop_events(ev, bad)) == 2
    assert not any({"hex", "reg", "actype"} & set(cols) for _, cols in FILES.values())


def _found(rows):
    d = pd.DataFrame(rows, columns=["day", "lat"])
    return d.assign(lon=75.0, start=pd.to_datetime(d["day"] + " 10:00:00.4", utc=True))


OLD = pd.DataFrame(
    {
        "false_position_id": [1, 2, 3],
        "date": ["2026-12-01", "2026-12-01", "2026-12-02"],
        "lat": [31.0, 30.0, 32.0],
        "lon": 75.0,
        "start_utc": ["2026-12-01 10:00:00+00:00"] * 2 + ["2026-12-02 10:00:00+00:00"],
    }
)


def test_published_positions_keep_their_order_when_days_are_added():
    new = _found([("2026-12-03", 29.0), ("2026-12-01", 30.0), ("2026-12-02", 32.0), ("2026-12-01", 31.0)])
    assert keep_order(new, OLD)["lat"].tolist() == [31.0, 30.0, 32.0, 29.0]


def test_an_update_stops_if_a_published_day_has_changed():
    with pytest.raises(SystemExit):
        keep_order(_found([("2026-12-01", 30.0), ("2026-12-02", 32.0)]), OLD)
    with pytest.raises(SystemExit):
        keep_order(
            _found([("2026-12-01", 30.0), ("2026-12-01", 31.0), ("2026-12-02", 32.0), ("2026-12-02", 28.0)]), OLD
        )


def test_monthly_update_covers_whole_months_without_gaps():
    assert last_month_end(dt.date(2027, 1, 3)) == "2026-12-31"
    assert missing_days({"2026-12-11", "2026-12-13"}, "2026-12-10", "2026-12-13") == ["2026-12-12"]


def test_a_changed_published_row_is_noticed():
    more = pd.concat([OLD, OLD.tail(1).assign(false_position_id=4, date="2026-12-03")], ignore_index=True)
    assert not changed(OLD, more, "2026-12-02")
    assert changed(OLD, more.assign(lat=30.0), "2026-12-02")
