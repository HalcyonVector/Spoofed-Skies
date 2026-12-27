"""Synthetic spoofing: clean tracks plus injected coherent shifts to a fake point.

Three injection types:
    nic_high  positions jump to the phantom point while NIC stays at its clean value
    nic_low   same, but NIC drops to 0 (what integrity-based maps can see)
    drift     positions are dragged gradually toward the phantom point over
              RAMP_S seconds with NIC high: no single fix breaks the jump rule
Every fix carries a label so precision and recall can be measured per type.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import geo

RAMP_S = 600
KINDS = ("nic_high", "nic_low", "drift")


def clean_tracks(
    n_aircraft: int = 40,
    minutes: int = 60,
    step_s: int = 5,
    seed: int = 0,
    centre=(28.5562, 77.1000),
    radius_km: float = 120.0,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2030-01-01", tz="UTC")
    rows = []
    for a in range(n_aircraft):
        brg = rng.uniform(0, 360)
        r = rng.uniform(0, radius_km)
        lat = centre[0] + (r / 111.2) * np.cos(np.radians(brg))
        lon = centre[1] + (r / (111.2 * np.cos(np.radians(centre[0])))) * np.sin(np.radians(brg))
        trk, gs = rng.uniform(0, 360), rng.uniform(180, 460)
        alt = int(rng.choice(np.arange(3000, 39000, 1000)))
        off = rng.normal(150, 80)  # baro/geom offset for this aircraft
        nic = int(rng.choice([8, 8, 8, 9, 10]))
        n = minutes * 60 // step_s
        for k in range(n):
            trk = (trk + rng.normal(0, 0.3)) % 360
            d_km = gs * geo.KM_PER_NM * step_s / 3600.0
            lat += d_km / 111.2 * np.cos(np.radians(trk))
            lon += d_km / (111.2 * np.cos(np.radians(lat))) * np.sin(np.radians(trk))
            rows.append(
                (
                    t0 + pd.Timedelta(seconds=k * step_s),
                    f"s{a:05x}",
                    lat + rng.normal(0, 2e-5),
                    lon + rng.normal(0, 2e-5),
                    alt,
                    alt + off,
                    False,
                    gs,
                    trk,
                    0,
                    nic,
                    9,
                    3,
                    "adsb_icao",
                    0,
                )
            )
    cols = [
        "ts",
        "hex",
        "lat",
        "lon",
        "alt_baro",
        "alt_geom",
        "ground",
        "gs",
        "track",
        "vrate",
        "nic",
        "nacp",
        "sil",
        "src",
        "flags",
    ]
    df = pd.DataFrame(rows, columns=cols)
    df["label"] = 0
    df["inject"] = ""
    return df


def inject(
    df: pd.DataFrame, share: float = 0.3, phantom=(29.10, 77.60), seed: int = 1, min_s: int = 300, max_s: int = 1800
) -> pd.DataFrame:
    """Move a random share of aircraft to the phantom point for a random window."""
    rng = np.random.default_rng(seed)
    df = df.copy()
    hexes = df["hex"].unique()
    victims = rng.choice(hexes, size=max(1, int(len(hexes) * share)), replace=False)
    for h in victims:
        idx = df.index[df["hex"] == h]
        ts = df.loc[idx, "ts"]
        dur = rng.integers(min_s, max_s)
        start = ts.iloc[0] + pd.Timedelta(
            seconds=int(rng.integers(60, max(61, (ts.iloc[-1] - ts.iloc[0]).total_seconds() - dur)))
        )
        sel = idx[(ts >= start) & (ts < start + pd.Timedelta(seconds=int(dur)))]
        kind = KINDS[int(rng.integers(0, len(KINDS)))]
        if kind == "drift":
            el = (df.loc[sel, "ts"] - df.loc[sel, "ts"].iloc[0]).dt.total_seconds().to_numpy()
            frac = np.clip(el / RAMP_S, 0, 1)
            df.loc[sel, "lat"] = df.loc[sel, "lat"] + frac * (phantom[0] - df.loc[sel, "lat"])
            df.loc[sel, "lon"] = df.loc[sel, "lon"] + frac * (phantom[1] - df.loc[sel, "lon"])
        else:
            df.loc[sel, "lat"] = phantom[0] + rng.normal(0, 0.002, len(sel))
            df.loc[sel, "lon"] = phantom[1] + rng.normal(0, 0.002, len(sel))
        # GNSS altitude is shifted by spoofing, baro is not
        df.loc[sel, "alt_geom"] = df.loc[sel, "alt_geom"] + rng.normal(800, 200)
        if kind == "nic_low":
            df.loc[sel, "nic"] = 0
        df.loc[sel, "label"] = 1
        df.loc[sel, "inject"] = f"{h}:{kind}"
    return df
