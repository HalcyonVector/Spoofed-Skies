"""Drift detector: does the position agree with everything else the aircraft reports?

A gradual spoof never makes an impossible jump, so each report is compared with the last
two and five minutes of the same flight:

    residual    where the reported speed and heading say it should be, against where it says it is
    altitude    GPS altitude moving away from barometric altitude, which spoofing cannot touch
    motion      speed, acceleration and turning that do not suit the height

NIC is left out on purpose, so the detector also works when the aircraft claims good GPS.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

import geo

WINDOWS = (120.0, 300.0)
MAX_GAP_S = 60.0        # a longer silence starts a new stretch
MIN_SPAN_S = 60.0       # need this much history before judging
GRID_S = 30.0           # one judged report per aircraft per this many seconds
PERSIST = 3             # judged reports in a row above the threshold before it counts
KM = 111.195


def features(p: pd.DataFrame) -> pd.DataFrame:
    """p: hex, t (seconds), lat, lon, alt_baro, alt_geom, gs, track. Returns one row per judged report."""
    p = p.sort_values(["hex", "t"], kind="stable").reset_index(drop=True)
    code = pd.factorize(p["hex"])[0]
    t = p["t"].to_numpy(float)
    dt = np.diff(t, prepend=t[0])
    new = np.r_[True, (code[1:] != code[:-1]) | (dt[1:] > MAX_GAP_S)]
    seg = np.cumsum(new) - 1
    g = p.groupby(seg)
    gs, trk = g["gs"].ffill().to_numpy(float), np.radians(g["track"].ffill().to_numpy(float))
    lat, lon = p["lat"].to_numpy(float), p["lon"].to_numpy(float)
    coslat = np.cos(np.radians(lat))
    vx, vy = gs * np.sin(trk) * geo.KM_PER_NM / 3600, gs * np.cos(trk) * geo.KM_PER_NM / 3600
    ok = np.isfinite(vx)
    vx, vy = np.where(ok, vx, 0), np.where(ok, vy, 0)
    step = np.where(new, 0, dt)
    avg = lambda v: (v + np.r_[v[0], v[:-1]]) / 2 * step  # noqa: E731
    Ix, Iy, Il = np.cumsum(avg(vx)), np.cumsum(avg(vy)), np.cumsum(avg(np.where(ok, gs, 0) * geo.KM_PER_NM / 3600))
    dx = np.where(new, 0, np.diff(lon, prepend=lon[0]) * coslat * KM)
    dy = np.where(new, 0, np.diff(lat, prepend=lat[0]) * KM)
    X, Y = np.cumsum(dx), np.cumsum(dy)
    ab, ag = g["alt_baro"].ffill().to_numpy(float), g["alt_geom"].ffill().to_numpy(float)
    off = ag - ab
    start = np.flatnonzero(new)[seg]
    # time on one increasing axis, so every window start can be found in one search
    axis = t - t[start] + seg * 1e6
    bad = np.cumsum(~ok)
    f = pd.DataFrame({"hex": p["hex"], "t": t, "lat": lat, "lon": lon, "seg": seg, "alt": ab, "gs": gs})
    for w in WINDOWS:
        j = np.maximum(np.searchsorted(axis, axis - w), start)
        span = t - t[j]
        with np.errstate(divide="ignore", invalid="ignore"):
            rx, ry = (X - X[j]) - (Ix - Ix[j]), (Y - Y[j]) - (Iy - Iy[j])
            n = f"{w:.0f}"
            f[f"res_km_{n}"] = np.where(bad - bad[j] > 0, np.nan, np.hypot(rx, ry))
            f[f"res_rate_{n}"] = f[f"res_km_{n}"] / span * 3600
            f[f"res_share_{n}"] = f[f"res_km_{n}"] / np.maximum(Il - Il[j], 0.5)
            f[f"alt_shift_{n}"] = np.abs(off - off[j])
            f[f"alt_rate_{n}"] = np.abs(off - off[j]) / span * 60
            # the two altitudes part a little in any climb, so the height change is judged alongside
            f[f"climb_{n}"] = np.abs(ab - ab[j])
            f[f"alt_excess_{n}"] = f[f"alt_shift_{n}"] - 0.06 * f[f"climb_{n}"]
            f[f"accel_{n}"] = np.abs(gs - gs[j]) / span
            turn = np.abs((np.degrees(trk - trk[j]) + 180) % 360 - 180)
            f[f"turn_{n}"] = turn / span
            f[f"straight_{n}"] = np.hypot(X - X[j], Y - Y[j]) / np.maximum(Il - Il[j], 0.5)
        f[f"span_{n}"] = span
    f["slow_for_height"] = gs / (120 + np.nan_to_num(ab) / 150)
    f["alt_offset"] = np.abs(off - pd.Series(off).groupby(code).transform("median").to_numpy())
    f["src"] = p["row"].to_numpy() if "row" in p else np.arange(len(p))
    f = f[f["span_120"] >= MIN_SPAN_S]
    cell = np.floor(f["t"] / GRID_S)
    return f[~pd.DataFrame({"h": f["hex"], "c": cell}).duplicated(keep="last")].reset_index(drop=True)


SKIP = {"hex", "t", "lat", "lon", "seg", "src", "alt", "gs", "span_120", "span_300"}


def columns(f: pd.DataFrame) -> list[str]:
    return [c for c in f.columns if c not in SKIP and c not in ("label", "kind", "case", "scene")]


def train(f: pd.DataFrame, y: np.ndarray, seed: int = 0) -> HistGradientBoostingClassifier:
    m = HistGradientBoostingClassifier(max_iter=250, learning_rate=0.06, max_leaf_nodes=23, l2_regularization=1.0,
                                       min_samples_leaf=200, class_weight="balanced", random_state=seed)
    return m.fit(f[columns(f)], y)


def persistent(f: pd.DataFrame, score: np.ndarray, thr: float) -> np.ndarray:
    """Reports above the threshold for PERSIST judged reports in a row (and the ones leading up to it)."""
    hit = score >= thr
    key = f["hex"].ne(f["hex"].shift()) | f["seg"].ne(f["seg"].shift()) | pd.Series(hit).ne(pd.Series(hit).shift())
    run = key.cumsum()
    return hit & (run.map(run.value_counts()).to_numpy() >= PERSIST)


def episodes(f: pd.DataFrame, flag: np.ndarray) -> int:
    """Separate alarms: flagged stretches of one aircraft, joined when under 10 minutes apart."""
    h = f.loc[flag, ["hex", "t"]]
    return int((h["hex"].ne(h["hex"].shift()) | (h["t"].diff() > 600)).sum())
