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

import re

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

# Too slow for altitude: a jet cannot fly level or descend at under ~110 kt ground
# speed at altitude. Spoofers broadcast their own velocity with the false position
# (Delhi 5 Nov 2025: ~97 kt in one phase, ~10 kt in the next; Myanmar: 20-45 kt),
# and when the false position moves, the stationary check above misses it.
# Light aircraft and helicopters fly this slowly for real, so only jet types count.
SLOW_MAX_GS = 110.0
SLOW_MIN_ALT = 2000
SLOW_MIN_S = 10.0
SLOW_MIN_FIXES = 2  # victims are often seen briefly; the 3-aircraft cluster rule is the guard
JET_TYPES = re.compile(
    r"^(A[0-9]{2}[0-9N]|A3[0-9]{2}|BCS[0-9]|B7[0-9][0-9A-Z]|B3[0-9]M|B52"
    r"|E[0-9]{3}|E[0-9]{2}[A-Z]|E5[05]P|CRJ[0-9X]|C[0-9]{2}[A-Z]|CL[0-9]{2}|GL[0-9A-Z]{2}|GLF[0-9]"
    r"|F2TH|F900|FA[0-9]{2}X?|FA[0-9][A-Z]|LJ[0-9]{2}|H25[A-C]|PRM1|HDJT|MD[0-9]{2}|IL[0-9]{2}"
    r"|SU95|C17|A400|K35R|T204|T154|Y20|J328)$"
)


def is_jet(actype) -> bool:
    return isinstance(actype, str) and bool(JET_TYPES.match(actype))


# ADS-B emitter categories: A3 large, A4 B757-class, A5 heavy are always jets or
# fast turboprops that cannot fly this slowly at altitude. A2 (small) and A6 (high
# performance) mix jets with turboprops, so they still need a jet type. A0 means
# "no information". Everything else (light, rotorcraft, gliders, UAV) is excluded.
# Taxiing aircraft whose transponder still says "airborne" look like slow jets at
# field elevation (found on the starter set: 44 "victims" at Bengaluru airport at
# ~2,900 ft, 22 kt). Near places where aircraft report on-ground that day, a slow
# run only counts when it is SLOW_MIN_AGL above the lowest altitude seen there.
AIRPORT_RADIUS_KM = 5.0
SLOW_MIN_AGL = 2000
# Final approach into a strong headwind can bring a jet under 110 kt ground speed
# (starter set: sites 9-10 km out on the extended centrelines at Hyderabad and IGI,
# 1,000-2,000 ft above ground). Inside APPROACH_RADIUS_KM of on-ground activity a
# slow run needs a ground speed no landing jet reaches.
APPROACH_RADIUS_KM = 15.0
APPROACH_MAX_GS = 70.0

FAST_CATEGORIES = {"A3", "A4", "A5"}
TYPE_CHECK_CATEGORIES = {"A2", "A6", "A0"}


def fast_aircraft(actype, category) -> bool:
    """Can this aircraft not fly under SLOW_MAX_GS at altitude? Category first, type as fallback."""
    if isinstance(category, str):
        if category in FAST_CATEGORIES:
            return True
        if category not in TYPE_CHECK_CATEGORIES:
            return False
    return is_jet(actype)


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

    f = pd.DataFrame(
        {
            "ts": p["ts"],
            "hex": p["hex"],
            "lat": lat,
            "lon": lon,
            "alt_baro": alt_b,
            "gs": gs,
            "nic": p["nic"].astype(float),
            "nacp": p["nacp"].astype(float),
            "dt_s": dt_s,
            "dist_km": dist,
            "implied_kt": implied_kt,
            "speed_ratio": speed_ratio,
            "heading_err": heading_err,
            "baro_geom_dev": np.abs(bg - bg_med),
        }
    )
    first = ~same.to_numpy()
    f.loc[first, ["dt_s", "dist_km", "implied_kt", "speed_ratio", "heading_err"]] = np.nan
    return f


def rule_flags(f: pd.DataFrame) -> pd.Series:
    return (
        (f["dt_s"] > 0)
        & (f["dt_s"] <= JUMP_MAX_DT_S)
        & (f["dist_km"] >= JUMP_MIN_KM)
        & (f["implied_kt"] >= JUMP_MIN_KT)
    )


def jumps(points: pd.DataFrame, feats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Rule-flagged jumps with landing point, dwell and NIC evidence."""
    f = fix_features(points) if feats is None else feats
    idx = np.flatnonzero(rule_flags(f).to_numpy())
    cols = [
        "jump_id",
        "hex",
        "ts",
        "from_lat",
        "from_lon",
        "lat",
        "lon",
        "alt_baro",
        "gs",
        "dist_km",
        "implied_kt",
        "nic_before",
        "nic_after",
        "dwell_fixes",
        "dwell_s",
        "frozen",
    ]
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
        rows.append(
            (
                k,
                hexes[i],
                f["ts"].iat[i],
                lat[i - 1],
                lon[i - 1],
                lat[i],
                lon[i],
                f["alt_baro"].iat[i],
                gs[i],
                f["dist_km"].iat[i],
                f["implied_kt"].iat[i],
                nic[i - 1],
                nic_after,
                dwell_fixes,
                dwell_s,
                bool(moving and dwell_s >= 60),
            )
        )
    return pd.DataFrame(rows, columns=cols)


def rule_segments(f: pd.DataFrame, j: pd.DataFrame | None = None) -> np.ndarray:
    """Rule baseline at fix level: a jump plus the fixes that dwell at its landing point."""
    j = jumps(None, f) if j is None else j
    mask = np.zeros(len(f), dtype=bool)
    key = pd.Series(np.arange(len(f)), index=pd.MultiIndex.from_arrays([f["hex"], f["ts"]]))
    for r in j.itertuples():
        i = key.get((r.hex, r.ts))
        if i is not None:
            mask[int(i) : int(i) + 1 + int(r.dwell_fixes)] = True
    return mask


def stationary_runs(points: pd.DataFrame, feats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Airborne runs that stay within STATION_RADIUS_KM for at least STATION_MIN_S.

    Returned in the same shape as `jumps` so both can feed phantom clustering:
    (lat, lon) is the first fix of the run, (from_lat, from_lon) the last fix
    before it when one exists within ENTRY_LOOKBACK_S and outside the run radius.
    """
    f = fix_features(points) if feats is None else feats
    cols = [
        "jump_id",
        "hex",
        "ts",
        "from_lat",
        "from_lon",
        "lat",
        "lon",
        "alt_baro",
        "gs",
        "dist_km",
        "implied_kt",
        "nic_before",
        "nic_after",
        "dwell_fixes",
        "dwell_s",
        "frozen",
    ]
    f = f[f["alt_baro"].fillna(0) > STATION_MIN_ALT].reset_index(drop=True)
    if f.empty:
        return pd.DataFrame(columns=cols)
    hexes = f["hex"].to_numpy()
    t = (f["ts"] - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds().to_numpy()
    lat, lon, nic = f["lat"].to_numpy(), f["lon"].to_numpy(), f["nic"].to_numpy()
    n, i, rows = len(f), 0, []
    while i < n:
        j = i
        while (
            j + 1 < n
            and hexes[j + 1] == hexes[i]
            and t[j + 1] - t[j] <= STATION_MAX_GAP_S
            and geo.haversine_km(lat[i], lon[i], lat[j + 1], lon[j + 1]) <= STATION_RADIUS_KM
        ):
            j += 1
        if t[j] - t[i] >= STATION_MIN_S and j - i + 1 >= STATION_MIN_FIXES:
            k = i - 1
            prev = (
                k >= 0
                and hexes[k] == hexes[i]
                and t[i] - t[k] <= ENTRY_LOOKBACK_S
                and geo.haversine_km(lat[k], lon[k], lat[i], lon[i]) > STATION_RADIUS_KM
            )
            seg = nic[i : j + 1]
            rows.append(
                (
                    -1,
                    hexes[i],
                    f["ts"].iat[i],
                    lat[k] if prev else np.nan,
                    lon[k] if prev else np.nan,
                    lat[i],
                    lon[i],
                    f["alt_baro"].iat[i],
                    float(np.nanmedian(f["gs"].to_numpy()[i : j + 1])),
                    float(geo.haversine_km(lat[k], lon[k], lat[i], lon[i])) if prev else np.nan,
                    np.nan,
                    nic[k] if prev else np.nan,
                    float(np.nanmin(seg)) if np.isfinite(seg).any() else np.nan,
                    j - i,
                    t[j] - t[i],
                    True,
                )
            )
        i = j + 1
    return pd.DataFrame(rows, columns=cols)


def entries(points: pd.DataFrame, feats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Every way an aircraft can enter a spoofed position: rule jumps, stationary runs
    and (when aircraft types are known) jets flying too slowly for their altitude.

    A stationary run that starts at a jump landing is the same entry and is dropped.
    """
    f = fix_features(points) if feats is None else feats
    j = jumps(None, f).assign(kind="jump")
    s = stationary_runs(None, f).assign(kind="stationary")
    if not j.empty and not s.empty:
        key = set(zip(j["hex"], j["ts"]))
        s = s[[(h, t) not in key for h, t in zip(s["hex"], s["ts"])]]
    parts = [j, s]
    if points is not None and ("actype" in points or "category" in points):
        parts.append(slow_runs(points).assign(kind="slow"))
    parts = [x for x in parts if not x.empty]
    e = pd.concat(parts, ignore_index=True) if parts else j.iloc[0:0]
    e = e.sort_values("ts").reset_index(drop=True)
    e["jump_id"] = np.arange(len(e))
    return e


def _airport_context(points: pd.DataFrame):
    """Return f(lat, lon) -> (field floor altitude or None, inside approach radius?).

    Airports are wherever aircraft report on-ground that day. The floor is the
    lowest airborne altitude seen within AIRPORT_RADIUS_KM, a proxy for field
    elevation (taxiing transponders that still say "airborne" report it).
    """
    from sklearn.neighbors import BallTree

    known = np.array([[a[1], a[2]] for a in geo.AIRPORTS.values()])
    known_tree = BallTree(np.radians(known), metric="haversine")

    def near_known(x) -> bool:
        # receivers often miss surface traffic, so listed airports always count
        return bool(known_tree.query_radius(x, r=APPROACH_RADIUS_KM / geo.EARTH_R_KM, count_only=True)[0])

    g = points[points["ground"]]
    if g.empty:
        return lambda lat, lon: (None, near_known(np.radians([[lat, lon]])))
    cells = np.unique(np.round(g[["lat", "lon"]].to_numpy(), 2), axis=0)
    tree = BallTree(np.radians(cells), metric="haversine")
    air = points[(~points["ground"]) & points["alt_baro"].notna()]
    air_xy = np.radians(air[["lat", "lon"]].to_numpy())
    near_ground = tree.query_radius(air_xy, r=AIRPORT_RADIUS_KM / geo.EARTH_R_KM, count_only=True) > 0
    low = air[near_ground]
    low_tree = BallTree(np.radians(low[["lat", "lon"]].to_numpy()), metric="haversine") if len(low) else None
    low_alt = low["alt_baro"].astype(float).to_numpy()

    def context(lat, lon):
        x = np.radians([[lat, lon]])
        approach = bool(tree.query_radius(x, r=APPROACH_RADIUS_KM / geo.EARTH_R_KM, count_only=True)[0]) or near_known(
            x
        )
        if not tree.query_radius(x, r=AIRPORT_RADIUS_KM / geo.EARTH_R_KM, count_only=True)[0] or low_tree is None:
            return None, approach
        idx = low_tree.query_radius(x, r=AIRPORT_RADIUS_KM / geo.EARTH_R_KM)[0]
        return (float(np.min(low_alt[idx])) if len(idx) else None), approach

    return context


def slow_runs(points: pd.DataFrame) -> pd.DataFrame:
    """Jet aircraft reporting a ground speed impossible for their altitude.

    The entry point is the centroid of the run, not its first fix: victims of a
    moving phantom (a spoofed orbit) enter it at different places on the orbit,
    but share its centre.
    """
    cols = [
        "jump_id",
        "hex",
        "ts",
        "from_lat",
        "from_lon",
        "lat",
        "lon",
        "alt_baro",
        "gs",
        "dist_km",
        "implied_kt",
        "nic_before",
        "nic_after",
        "dwell_fixes",
        "dwell_s",
        "frozen",
    ]
    p = points[(~points["ground"]) & points["src"].isin(GNSS_SOURCES)]
    cat = p["category"] if "category" in p else pd.Series(None, index=p.index, dtype=object)
    typ = p["actype"] if "actype" in p else pd.Series(None, index=p.index, dtype=object)
    fast = [fast_aircraft(t, c) for t, c in zip(typ, cat)]
    p = p[np.asarray(fast, dtype=bool)].sort_values(["hex", "ts"], kind="stable").reset_index(drop=True)
    if p.empty:
        return pd.DataFrame(columns=cols)
    # a fix without a speed does not break a run: carry the last speed forward a little
    gs = p["gs"].astype(float).groupby(p["hex"]).ffill(limit=3)
    slow = (p["alt_baro"].astype(float).fillna(0) >= SLOW_MIN_ALT) & (gs <= SLOW_MAX_GS)
    brk = (
        (slow != slow.shift())
        | (p["hex"] != p["hex"].shift())
        | (p["ts"].diff().dt.total_seconds() > STATION_MAX_GAP_S)
    )
    p = p.assign(run=brk.cumsum(), nicf=p["nic"].astype(float))
    airport = _airport_context(points)
    out = []
    for _run, g in p[slow].groupby("run", sort=False):
        dur = (g["ts"].iat[-1] - g["ts"].iat[0]).total_seconds()
        if dur < SLOW_MIN_S or len(g) < SLOW_MIN_FIXES:
            continue
        clat, clon = float(g["lat"].mean()), float(g["lon"].mean())
        alt_med = float(g["alt_baro"].astype(float).median())
        fl, approach = airport(clat, clon)
        if fl is not None and alt_med < fl + SLOW_MIN_AGL:
            continue  # taxiing at an airport, not flying
        if approach and float(g["gs"].astype(float).median()) > APPROACH_MAX_GS:
            continue  # landing into a headwind can be this slow
        i = g.index[0]
        k = i - 1
        prev = (
            k >= 0
            and p["hex"].iat[k] == p["hex"].iat[i]
            and (p["ts"].iat[i] - p["ts"].iat[k]).total_seconds() <= ENTRY_LOOKBACK_S
        )
        out.append(
            (
                -1,
                g["hex"].iat[0],
                g["ts"].iat[0],
                p["lat"].iat[k] if prev else np.nan,
                p["lon"].iat[k] if prev else np.nan,
                clat,
                clon,
                alt_med,
                float(g["gs"].astype(float).median()),
                np.nan,
                np.nan,
                p["nicf"].iat[k] if prev else np.nan,
                float(g["nicf"].min()) if g["nicf"].notna().any() else np.nan,
                len(g) - 1,
                dur,
                True,
            )
        )
    return pd.DataFrame(out, columns=cols)
