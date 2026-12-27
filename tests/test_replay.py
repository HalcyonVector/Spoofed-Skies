import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from atlas import replay


def test_thin_keeps_every_change_between_true_and_false():
    t = np.arange(0, 600, 5.0)
    false = (t >= 200) & (t < 300)
    k = replay.thin(t, false)
    assert k.sum() < len(t) / 2
    kept = t[k]
    assert {195.0, 200.0, 295.0, 300.0} <= set(kept)


@pytest.mark.parametrize("name", ["replay.json", "replay-latest.json"])
def test_published_replay_carries_no_identity(name):
    r = json.loads((Path(__file__).parents[1] / "site" / name).read_text())
    assert r["drawn"] == r["aircraft"] >= replay.MIN_AIRCRAFT
    for track in r["tracks"]:
        assert len(track) == 4
        dt, dy, dx, f = track
        assert len(dt) == len(dy) == len(dx) == len(f) and set(f) <= {"0", "1"}
        assert all(isinstance(v, int) for v in dt + dy + dx)


def cases():
    return pd.DataFrame(
        [
            ["2026-12-11", 30.84, 75.63, "india", 9],
            ["2026-12-12", 30.84, 75.63, "india", 42],
            ["2026-12-12", 32.2, 75.3, "border", 18],
            ["2026-12-12", 14.63, 97.9, "outside", 75],
            ["2026-12-13", 32.2, 75.3, "border", 5],
        ],
        columns=["day", "lat", "lon", "side", "aircraft"],
    )


def test_latest_case_is_the_largest_in_or_beside_india():
    assert replay.largest(cases(), "2026-12-12")["aircraft"] == 42
    assert replay.largest(cases(), "2026-12-13") is None  # too small, so the earlier replay stays
    assert replay.largest(cases(), "2026-12-14") is None


def test_earlier_days_count_only_the_same_place():
    ph = cases()
    assert replay.days_before(ph, ph.iloc[1]) == 1
    assert replay.days_before(ph, ph.iloc[0]) == 0
    assert replay.days_before(ph, ph.iloc[4]) == 1


def test_place_in_words():
    assert replay.where(30.8404, 75.6336) == "22 km west of Ludhiana"
