"""Isolation Forest over rolling 2-minute windows of fix features."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

FEATURES = ["log_speed_ratio", "heading_err", "baro_geom_dev", "log_dist"]


def window_features(f: pd.DataFrame, window: str = "120s") -> pd.DataFrame:
    x = pd.DataFrame(
        {
            "ts": f["ts"],
            "hex": f["hex"],
            "log_speed_ratio": np.log1p(f["speed_ratio"].clip(lower=0)),
            "heading_err": f["heading_err"],
            "baro_geom_dev": f["baro_geom_dev"],
            "log_dist": np.log1p(f["dist_km"]),
        }
    )
    out = []
    for _, g in x.groupby("hex", sort=False):
        r = g.set_index("ts")[FEATURES].rolling(window).max()
        out.append(r.reset_index(drop=True).set_axis(g.index))
    w = pd.concat(out).reindex(x.index)
    return w.fillna(w.median()).fillna(0.0)


def fit_score(f: pd.DataFrame, contamination: float | str = "auto", seed: int = 0) -> np.ndarray:
    X = window_features(f)
    m = IsolationForest(n_estimators=200, contamination=contamination, random_state=seed)
    m.fit(X)
    return -m.score_samples(X)  # higher = more anomalous
