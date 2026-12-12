import json
from pathlib import Path

import numpy as np

from atlas import replay


def test_thin_keeps_every_change_between_true_and_false():
    t = np.arange(0, 600, 5.0)
    false = (t >= 200) & (t < 300)
    k = replay.thin(t, false)
    assert k.sum() < len(t) / 2
    kept = t[k]
    assert {195.0, 200.0, 295.0, 300.0} <= set(kept)


def test_published_replay_carries_no_identity():
    r = json.loads((Path(__file__).parents[1] / "site" / "replay.json").read_text())
    assert r["drawn"] == r["aircraft"] == 62
    for dt, dy, dx, f in r["tracks"]:
        assert len(dt) == len(dy) == len(dx) == len(f) and set(f) <= {"0", "1"}
        assert all(isinstance(v, int) for v in dt + dy + dx)
