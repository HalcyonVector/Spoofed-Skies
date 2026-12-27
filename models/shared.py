"""False positions from model alarms: several aircraft, one place, one speed.

A single alarm can be a faulty transponder. It only counts when at least three different
aircraft raise one within 2 km and six hours of each other, all report nearly the same ground
speed, and at least one of them is too high to be flying that slowly. Aircraft on a real
approach or holding pattern share a place, but not a speed across such different heights.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

import geo

EPS_KM, MIN_AIRCRAFT, WINDOW_S = 2.0, 3, 6 * 3600
SAME_KT = 4.0  # speeds within this of each other
MIN_KT = 60.0  # below this the rules already see an aircraft standing still
SPREAD_FT = 8000.0  # heights at least this far apart
HIGH_FT, MAX_KT = 14000.0, 230.0  # one aircraft above this height while slower than this
KNOWN_KM = 8.0
COLS = ["day", "start", "end", "lat", "lon", "aircraft", "speed_kt", "alt_min", "alt_max", "hexes"]


def clusters(a: pd.DataFrame) -> pd.DataFrame:
    """a: model alarms of any number of days."""
    out = []
    for day, d in a[a["gs"].between(MIN_KT, MAX_KT)].groupby("day"):
        if d["hex"].nunique() < MIN_AIRCRAFT:
            continue
        # distance in units of the limit, the largest of place, speed and time
        x = np.column_stack(
            [
                d["lat"] * 111.2 / EPS_KM,
                d["lon"] * 111.2 * np.cos(np.radians(d["lat"])) / EPS_KM,
                d["gs"] / SAME_KT,
                d["start"] / WINDOW_S,
            ]
        )
        lab = DBSCAN(eps=1.0, min_samples=MIN_AIRCRAFT, metric="chebyshev").fit_predict(x)
        for k in set(lab) - {-1}:
            g = d[lab == k]
            if (
                g["hex"].nunique() < MIN_AIRCRAFT
                or g["alt"].max() < HIGH_FT
                or g["alt"].max() - g["alt"].min() < SPREAD_FT
            ):
                continue
            out.append(
                (
                    day,
                    g["start"].min(),
                    g["end"].max(),
                    g["lat"].median(),
                    g["lon"].median(),
                    g["hex"].nunique(),
                    g["gs"].median(),
                    g["alt"].min(),
                    g["alt"].max(),
                    ",".join(sorted(g["hex"].unique())),
                )
            )
    return pd.DataFrame(out, columns=COLS).sort_values(["day", "start"], ignore_index=True)


def new_only(c: pd.DataFrame, ph: pd.DataFrame) -> pd.Series:
    """True where the rules have no false position within KNOWN_KM that day."""
    by = {d: g for d, g in ph.groupby(ph["day"].astype(str))}
    return pd.Series(
        [
            r.day not in by or geo.haversine_km(by[r.day]["lat"], by[r.day]["lon"], r.lat, r.lon).min() > KNOWN_KM
            for r in c.itertuples()
        ],
        index=c.index,
        dtype=bool,
    )
