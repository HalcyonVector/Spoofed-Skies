"""Phantom-point clustering: where do spoofers put aircraft?

Landing points of flagged jumps are clustered with DBSCAN (haversine metric)
inside rolling time windows. A cluster that collects several *different*
aircraft at nearly the same spot is one spoofing emitter's target point.
Clusters from overlapping windows that sit at the same place are merged.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

import geo

EPS_KM = 2.0
MIN_AIRCRAFT = 3
WINDOW = pd.Timedelta(hours=6)
STEP = pd.Timedelta(hours=3)
MERGE_KM = 5.0

COLS = [
    "phantom_id",
    "kinds",
    "lat",
    "lon",
    "start",
    "end",
    "aircraft",
    "jumps",
    "frozen_share",
    "nic_high_share",
    "alt_min",
    "alt_max",
    "origin_spread_km",
    "hexes",
    "jump_ids",
]


def _cluster(j: pd.DataFrame) -> list[set[int]]:
    if len(j) < MIN_AIRCRAFT:
        return []
    X = np.radians(j[["lat", "lon"]].to_numpy())
    labels = DBSCAN(eps=EPS_KM / geo.EARTH_R_KM, min_samples=MIN_AIRCRAFT, metric="haversine").fit_predict(X)
    out = []
    for lab in set(labels) - {-1}:
        members = j[labels == lab]
        if members["hex"].nunique() >= MIN_AIRCRAFT:
            out.append(set(members["jump_id"]))
    return out


def phantom_points(jumps: pd.DataFrame) -> pd.DataFrame:
    if jumps.empty:
        return pd.DataFrame(columns=COLS)
    j = jumps.sort_values("ts").reset_index(drop=True)
    t0 = j["ts"].min().floor("h")
    groups: list[set[int]] = []
    start = t0 - WINDOW + STEP
    while start <= j["ts"].max():
        w = j[(j["ts"] >= start) & (j["ts"] < start + WINDOW)]
        groups.extend(_cluster(w))
        start += STEP

    # merge clusters that share jumps or sit at the same place with overlapping time
    by_id = j.set_index("jump_id")
    merged: list[set[int]] = []
    for g in groups:
        g = set(g)
        c = by_id.loc[list(g)]
        lat, lon, ts0, ts1 = c["lat"].median(), c["lon"].median(), c["ts"].min(), c["ts"].max()
        hit = None
        for m in merged:
            mc = by_id.loc[list(m)]
            near = geo.haversine_km(lat, lon, mc["lat"].median(), mc["lon"].median()) <= MERGE_KM
            overlap = ts0 <= mc["ts"].max() + WINDOW and mc["ts"].min() <= ts1 + WINDOW
            if (m & g) or (near and overlap):
                hit = m
                break
        if hit is None:
            merged.append(g)
        else:
            hit |= g

    rows = []
    for k, m in enumerate(sorted(merged, key=lambda s: by_id.loc[list(s), "ts"].min())):
        c = by_id.loc[sorted(m)]
        rows.append(
            {
                "phantom_id": k,
                "kinds": ",".join(f"{a}:{b}" for a, b in c["kind"].value_counts().items()) if "kind" in c else "jump",
                "lat": float(c["lat"].median()),
                "lon": float(c["lon"].median()),
                "start": c["ts"].min(),
                "end": c["ts"].max(),
                "aircraft": int(c["hex"].nunique()),
                "jumps": int(len(c)),
                "frozen_share": float(c["frozen"].mean()),
                "nic_high_share": float((c["nic_after"] >= 7).mean()),
                "alt_min": float(np.nanmin(c["alt_baro"])) if c["alt_baro"].notna().any() else np.nan,
                "alt_max": float(np.nanmax(c["alt_baro"])) if c["alt_baro"].notna().any() else np.nan,
                # unrelated victims come from different places; one aircraft glitching does not
                "origin_spread_km": float(
                    np.nanmax(
                        geo.haversine_km(c["from_lat"].median(), c["from_lon"].median(), c["from_lat"], c["from_lon"])
                    )
                )
                if c["from_lat"].notna().any()
                else np.nan,
                "hexes": ",".join(sorted(c["hex"].unique())),
                "jump_ids": ",".join(map(str, sorted(m))),
            }
        )
    return pd.DataFrame(rows, columns=COLS)


def emitter_footprint(jumps: pd.DataFrame, phantom: pd.Series) -> dict:
    """Where aircraft were when they were captured: approximates the spoofer's reach."""
    ids = [int(x) for x in str(phantom["jump_ids"]).split(",") if x]
    c = jumps[jumps["jump_id"].isin(ids)]
    return {
        "capture_lat": float(c["from_lat"].median()),
        "capture_lon": float(c["from_lon"].median()),
        "capture_radius_km": float(
            np.nanmax(geo.haversine_km(c["from_lat"].median(), c["from_lon"].median(), c["from_lat"], c["from_lon"]))
        )
        if c["from_lat"].notna().any()
        else float("nan"),
    }
