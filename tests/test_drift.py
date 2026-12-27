import datetime as dt

import numpy as np
import pandas as pd

from atlas import update
from models import drift, shared


def track(hex_="a", n=120, step=5.0, gs=420.0, pull_km=0.0):
    """Due north at a steady speed, with the reported position pulled east over the second half."""
    t = np.arange(n) * step
    km = np.cumsum(np.full(n, gs * 1.852 / 3600 * step))
    east = np.clip((np.arange(n) - n / 2) / (n / 2), 0, 1) * pull_km
    return pd.DataFrame(
        {
            "hex": hex_,
            "t": t,
            "lat": 28 + km / drift.KM,
            "lon": 77 + east / drift.KM / np.cos(np.radians(28)),
            "alt_baro": 35000.0,
            "alt_geom": 35500.0,
            "gs": gs,
            "track": 0.0,
        }
    )


def test_features_measure_the_pull_and_stay_small_in_normal_flight():
    ok, off = drift.features(track()), drift.features(track(pull_km=20))
    assert ok["res_km_300"].max() < 1.0
    assert 17 < off["res_km_300"].max() < 23


def test_silence_starts_a_new_stretch():
    p = track()
    p.loc[60:, "t"] += 600
    assert drift.features(p)["seg"].nunique() == 2


def test_shared_alarms_need_company_one_speed_and_a_high_aircraft():
    a = pd.DataFrame(
        {
            "day": "d",
            "hex": list("abc"),
            "start": [0.0, 900, 1800],
            "end": [300.0, 1200, 2100],
            "lat": 28.66,
            "lon": 77.25,
            "alt": [3000.0, 9000, 22000],
            "gs": [155.5, 155.8, 155.6],
        }
    )
    assert len(shared.clusters(a)) == 1
    assert len(shared.clusters(a.assign(gs=[140.0, 155.0, 170.0]))) == 0  # an approach: different speeds
    assert len(shared.clusters(a.assign(alt=[3000.0, 3500, 4000]))) == 0  # a low holding pattern
    assert len(shared.clusters(a[a["hex"] != "c"])) == 0


def test_update_catches_up_on_missed_days(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "D", tmp_path)
    pd.DataFrame({"day": ["2026-12-08", "2026-12-10"]}).to_csv(tmp_path / "summary.csv", index=False)
    assert update.plan(4, dt.date(2026, 12, 12)) == ["2026-12-09", "2026-12-11"]
    pd.DataFrame({"day": ["2026-12-09", "2026-12-10"], "x": [1, 2]}).to_parquet(tmp_path / "t.parquet")
    update.append("t", pd.DataFrame({"x": [5, 6]}), "2026-12-10")
    assert pd.read_parquet(tmp_path / "t.parquet")["x"].tolist() == [1, 5, 6]
