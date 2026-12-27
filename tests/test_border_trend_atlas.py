import numpy as np
import pandas as pd

from atlas.build import artefact, describe
from studies.border_trend import STRATA, footprint, thin, thin_uniform


def _points(n_ac, fixes=10):
    return pd.DataFrame(
        [
            {
                "hex": f"a{i:03d}",
                "ts": pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(minutes=5 * k),
                "hour": 5 * k // 60,
                "cla": 32.0,
                "clo": 75.0,
                "band": 2,
            }
            for i in range(n_ac)
            for k in range(fixes)
        ]
    )


def test_footprint_thinning_respects_the_early_days_cap():
    early, late = _points(5), _points(40)
    q = thin(late, *footprint(early), np.random.default_rng(0))
    assert q.groupby(STRATA)["hex"].nunique().max() <= 5
    # a cell the early day never saw is dropped entirely
    assert thin(late.assign(cla=30.0), *footprint(early), np.random.default_rng(0)).empty


def test_uniform_thinning_matches_aircraft_hours_and_keeps_whole_aircraft():
    late = _points(40)
    q = thin_uniform(late, 10, 100.0, np.random.default_rng(0))
    assert len(q[["hex", "hour"]].drop_duplicates()) <= 10
    assert q.groupby("hex").size().eq(10).all()


def test_artefact_needs_jumps_only_no_hold_and_healthy_nic():
    ph = pd.DataFrame(
        {
            "kinds": ["jump:8", "jump:8", "jump:3,slow:2", "jump:8"],
            "frozen_share": [0.0, 0.5, 0.0, 0.0],
            "nic_high_share": [1.0, 1.0, 1.0, 0.1],
        }
    )
    assert artefact(ph).tolist() == [True, False, False, False]


def test_describe_gives_distance_and_direction():
    assert describe(29.9, 73.4) == "46 km W of Sri Ganganagar"
    assert describe(28.62, 77.21) == "At Delhi"
