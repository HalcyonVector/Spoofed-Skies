"""Spoofing features and the rule baseline.

Works per aircraft on consecutive airborne fixes. Nothing here uses NIC to
decide whether a fix is spoofed: NIC is only carried along as evidence, so
spoofing that keeps NIC high is still caught (the point of study 2).

Outputs
    fix_features(points)  one row per fix with physics features (model input)
    jumps(points)         one row per rule-flagged position jump, with the
                          landing point, the dwell there and the NIC around it
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import geo

GNSS_SOURCES = ("adsb_icao", "adsb_icao_nt", "adsr_icao", "adsb_other", "adsr_other")

# Rule thresholds (the baseline the ML models have to beat)
JUMP_MAX_DT_S = 120
JUMP_MIN_KM = 5.0
JUMP_MIN_KT = 1200.0
DWELL_RADIUS_KM = 2.0
DWELL_WINDOW_S = 15 * 60
DWELL_MIN_GS = 100.0

# Stationary while airborne: a fixed-wing aircraft cannot hold position, so a run of
# fixes that stays inside STATION_RADIUS_KM for STATION_MIN_S at altitude is a
# spoofed position. Real victims enter such runs after coverage gaps, which the
# jump rule (dt <= 120 s) misses. Slow orbiting light aircraft also trigger it,
# which is why phantom clustering needs several unrelated aircraft.
STATION_RADIUS_KM = 1.0
STATION_MIN_S = 60.0
STATION_MIN_FIXES = 4
STATION_MIN_ALT = 1000
STATION_MAX_GAP_S = 120.0
ENTRY_LOOKBACK_S = 15 * 60


def _airborne_gnss(points: pd.DataFrame) -> pd.DataFrame:
    p = points[(~points["ground"]) & points["src"].isin(GNSS_SOURCES)]
    return p.sort_values(["hex", "ts"], kind="stable").reset_index(drop=True)


def fix_features(points: pd.DataFrame) -> pd.DataFrame:
    """Physics-consistency features for every airborne GNSS fix."""
    p = _airborne_gnss(points)
    same = p["hex"].eq(p["hex"].shift())
    t = (p["ts"] - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy()
    lat, lon = p["lat"].to_numpy(), p["lon"].to_numpy()
    plat, plon = np.roll(lat, 1), np.roll(lon, 1)
    dt_s = t - np.roll(t, 1)
    dist = geo.haversine_km(plat, plon, lat, lon)
    gs = p["gs"].astype(float).to_numpy()
    pgs = np.roll(gs, 1)
    track = p["track"].astype(float).to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        implied_kt = np.where(dt_s > 0, dist / geo.KM_PER_NM / (dt_s / 3600.0), np.nan)
        gs_ref = np.fmax(gs, pgs)
        speed_ratio = implied_kt / np.where(gs_ref > 30, gs_ref, np.nan)
    pos_bearing = geo.bearing_deg(plat, plon, lat, lon)
    heading_err = np.where(dist > 0.2, geo.angle_diff(pos_bearing, track), np.nan)

    alt_b = p["alt_baro"].astype(float).to_numpy()
    alt_g = p["alt_geom"].astype(float).to_numpy()
    bg = alt_g - alt_b
    # divergence from the aircraft's own typical baro-geom offset (weather shifts it slowly)
    bg_med = pd.Series(bg).groupby(p["hex"].to_numpy()).transform("median").to_numpy()

    f = pd.DataFrame({
        "ts": p["ts"], "hex": p["hex"], "lat": lat, "lon": lon,
        "alt_baro": alt_b, "gs": gs, "nic": p["nic"].astype(float), "nacp": p["nacp"].astype(float),
        "dt_s": dt_s, "dist_km": dist, "implied_kt": implied_kt, "speed_ratio": speed_ratio,
        "heading_err": heading_err, "baro_geom_dev": np.abs(bg - bg_med),
    })
    first = ~same.to_numpy()
    f.loc[first, ["dt_s", "dist_km", "implied_kt", "speed_ratio", "heading_err"]] = np.nan
    return f


def rule_flags(f: pd.DataFrame) -> pd.Series:
    return (
        (f["dt_s"] > 0) & (f["dt_s"] <= JUMP_MAX_DT_S)
        & (f["dist_km"] >= JUMP_MIN_KM) & (f["implied_kt"] >= JUMP_MIN_KT)
    )


def jumps(points: pd.DataFrame, feats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Rule-flagged jumps with landing point, dwell and NIC evidence."""
    f = fix_features(points) if feats is None else feats
    idx = np.flatnonzero(rule_flags(f).to_numpy())
    cols = ["jump_id", "hex", "ts", "from_lat", "from_lon", "lat", "lon", "alt_baro", "gs",
            "dist_km", "implied_kt", "nic_before", "nic_after", "dwell_fixes", "dwell_s", "frozen"]
    if len(idx) == 0:
        return pd.DataFrame(columns=cols)
    hexes = f["hex"].to_numpy()
    t = (f["ts"] - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy()
    lat, lon, gs, nic = f["lat"].to_numpy(), f["lon"].to_numpy(), f["gs"].to_numpy(), f["nic"].to_numpy()
    n = len(f)
    rows = []
    for k, i in enumerate(idx):
        # dwell: following fixes that stay near the landing point while the aircraft reports real speed
        j = i + 1
        while j < n and hexes[j] == hexes[i] and t[j] - t[i] <= DWELL_WINDOW_S:
            if geo.haversine_km(lat[i], lon[i], lat[j], lon[j]) > DWELL_RADIUS_KM:
                break
            j += 1
        dwell_fixes = j - i - 1
        dwell_s = (t[j - 1] - t[i]) if dwell_fixes else 0.0
        moving = np.nanmax(gs[i:j]) >= DWELL_MIN_GS if j > i else False
        nic_after = np.nanmin(nic[i:j]) if j > i and np.isfinite(nic[i:j]).any() else np.nan
        rows.append((
            k, hexes[i], f["ts"].iat[i], lat[i - 1], lon[i - 1], lat[i], lon[i],
            f["alt_baro"].iat[i], gs[i], f["dist_km"].iat[i], f["implied_kt"].iat[i],
            nic[i - 1], nic_after, dwell_fixes, dwell_s, bool(moving and dwell_s >= 60),
        ))
    return pd.DataFrame(rows, columns=cols)


def rule_segments(f: pd.DataFrame, j: pd.DataFrame | None = None) -> np.ndarray:
    """Rule baseline at fix level: a jump plus the fixes that dwell at its landing point."""
    j = jumps(None, f) if j is None else j
    mask = np.zeros(len(f), dtype=bool)
    key = pd.Series(np.arange(len(f)), index=pd.MultiIndex.from_arrays([f["hex"], f["ts"]]))
    for r in j.itertuples():
        i = key.get((r.hex, r.ts))
        if i is not None:
            mask[int(i): int(i) + 1 + int(r.dwell_fixes)] = True
    return mask


def stationary_runs(points: pd.DataFrame, feats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Airborne runs that stay within STATION_RADIUS_KM for at least STATION_MIN_S.

    Returned in the same shape as `jumps` so both can feed phantom clustering:
    (lat, lon) is the first fix of the run, (from_lat, from_lon) the last fix
    before it when one exists within ENTRY_LOOKBACK_S and outside the run radius.
    """
    f = fix_features(points) if feats is None else feats
    cols = ["jump_id", "hex", "ts", "from_lat", "from_lon", "lat", "lon", "alt_baro", "gs",
            "dist_km", "implied_kt", "nic_before", "nic_after", "dwell_fixes", "dwell_s", "frozen"]
    f = f[f["alt_baro"].fillna(0) > STATION_MIN_ALT].reset_index(drop=True)
    if f.empty:
        return pd.DataFrame(columns=cols)
    hexes = f["hex"].to_numpy()
    t = (f["ts"] - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy()
    lat, lon, nic = f["lat"].to_numpy(), f["lon"].to_numpy(), f["nic"].to_numpy()
    n, i, rows = len(f), 0, []
    while i < n:
        j = i
        while (j + 1 < n and hexes[j + 1] == hexes[i] and t[j + 1] - t[j] <= STATION_MAX_GAP_S
               and geo.haversine_km(lat[i], lon[i], lat[j + 1], lon[j + 1]) <= STATION_RADIUS_KM):
            j += 1
        if t[j] - t[i] >= STATION_MIN_S and j - i + 1 >= STATION_MIN_FIXES:
            k = i - 1
            prev = k >= 0 and hexes[k] == hexes[i] and t[i] - t[k] <= ENTRY_LOOKBACK_S \
                and geo.haversine_km(lat[k], lon[k], lat[i], lon[i]) > STATION_RADIUS_KM
            seg = nic[i:j + 1]
            rows.append((
                -1, hexes[i], f["ts"].iat[i],
                lat[k] if prev else np.nan, lon[k] if prev else np.nan, lat[i], lon[i],
                f["alt_baro"].iat[i], float(np.nanmedian(f["gs"].to_numpy()[i:j + 1])),
                float(geo.haversine_km(lat[k], lon[k], lat[i], lon[i])) if prev else np.nan, np.nan,
                nic[k] if prev else np.nan, float(np.nanmin(seg)) if np.isfinite(seg).any() else np.nan,
                j - i, t[j] - t[i], True,
            ))
        i = j + 1
    return pd.DataFrame(rows, columns=cols)


def entries(points: pd.DataFrame, feats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Every way an aircraft can enter a spoofed position: rule jumps plus stationary runs.

    A stationary run that starts at a jump landing is the same entry and is dropped.
    """
    f = fix_features(points) if feats is None else feats
    j = jumps(None, f).assign(kind="jump")
    s = stationary_runs(None, f).assign(kind="stationary")
    if not j.empty and not s.empty:
        key = set(zip(j["hex"], j["ts"]))
        s = s[[(h, t) not in key for h, t in zip(s["hex"], s["ts"])]]
    e = pd.concat([x for x in (j, s) if not x.empty], ignore_index=True) if (len(j) or len(s)) \
        else j.iloc[0:0]
    e = e.sort_values("ts").reset_index(drop=True)
    e["jump_id"] = np.arange(len(e))
    return e
