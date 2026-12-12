import numpy as np
import pandas as pd

from atlas.build import drop_events
from dataset.build import label, pseudonyms
from dataset.docs import FILES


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
    p = pd.concat([pd.DataFrame({"hex": "aaa", "ts": ts, "lat": far, "lon": at, "gs": [400.0] * 10 + [97.0] * 10}),
                   pd.DataFrame({"hex": "bbb", "ts": ts, "lat": 29.1, "lon": 77.6, "gs": 97.0})], ignore_index=True)
    p["t"] = (p["ts"] - ts[0]).dt.total_seconds()
    ph = pd.DataFrame({"false_position_id": [7], "lat": [29.1], "lon": [77.6], "start": [ts[10]], "end": [ts[-1]], "hexes": ["aaa,ccc"]})
    out = label(p, ph)
    assert (out[:10] == -1).all() and (out[10:20] == 7).all() and (out[20:] == -1).all()


def test_excluded_positions_take_their_events_with_them():
    ev = pd.DataFrame({"day": ["d", "d", "d"], "phantom_lat": [17.1, 18.0, np.nan], "phantom_lon": [78.1, 78.0, np.nan]})
    bad = pd.DataFrame({"day": ["d"], "lat": [17.1], "lon": [78.1]})
    assert len(drop_events(ev, bad)) == 2
    assert not any({"hex", "reg", "actype"} & set(cols) for _, cols in FILES.values())
