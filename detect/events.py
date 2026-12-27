"""Combine detector outputs into one event table.

type: jamming  = NIC collapses, positions stay plausible
      spoofing = positions move coherently to a false place (NIC may stay high)
      mixed    = a spoofing event overlapping a jamming event nearby
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import geo
from detect.phantom import emitter_footprint

MIX_KM = 150.0
EVENT_COLS = [
    "event_id",
    "start",
    "end",
    "type",
    "lat",
    "lon",
    "phantom_lat",
    "phantom_lon",
    "airport",
    "aircraft_count",
    "min_nic",
    "nic_high_throughout",
    "score",
]


def build(jam_events: pd.DataFrame, jumps: pd.DataFrame, phantoms: pd.DataFrame) -> pd.DataFrame:
    rows, used_jam = [], set()
    for _, ph in phantoms.iterrows():
        fp = emitter_footprint(jumps, ph)
        ids = [int(x) for x in str(ph["jump_ids"]).split(",") if x]
        c = jumps[jumps["jump_id"].isin(ids)]
        min_nic = (
            float(np.nanmin(c[["nic_before", "nic_after"]].to_numpy(dtype=float)))
            if c[["nic_before", "nic_after"]].notna().any().any()
            else np.nan
        )
        kind = "spoofing"
        for k, je in jam_events.iterrows():
            # jamming near where aircraft were captured, or at the phantom point itself
            # (spoofed low-NIC fixes are reported at the phantom, so gpsjam-style maps light up there)
            close = (
                np.nanmin(
                    [
                        geo.haversine_km(fp["capture_lat"], fp["capture_lon"], je["lat"], je["lon"]),
                        geo.haversine_km(ph["lat"], ph["lon"], je["lat"], je["lon"]),
                    ]
                )
                <= MIX_KM
            )
            if close and je["start"] <= ph["end"] and ph["start"] <= je["end"]:
                kind = "mixed"
                used_jam.add(k)
        # no capture position (every victim entered after a gap): fall back to the phantom
        clat = fp["capture_lat"] if np.isfinite(fp["capture_lat"]) else ph["lat"]
        clon = fp["capture_lon"] if np.isfinite(fp["capture_lon"]) else ph["lon"]
        rows.append(
            {
                "start": ph["start"],
                "end": ph["end"],
                "type": kind,
                "lat": clat,
                "lon": clon,
                "phantom_lat": ph["lat"],
                "phantom_lon": ph["lon"],
                "airport": geo.nearest_airport(clat, clon) or geo.nearest_airport(ph["lat"], ph["lon"], 100),
                "aircraft_count": int(ph["aircraft"]),
                "min_nic": min_nic,
                "nic_high_throughout": bool(np.isfinite(min_nic) and min_nic >= 7),
                "score": float(ph["aircraft"] * (0.5 + ph["frozen_share"])),
            }
        )
    for k, je in jam_events.iterrows():
        if k in used_jam:
            continue
        rows.append(
            {
                "start": je["start"],
                "end": je["end"],
                "type": "jamming",
                "lat": je["lat"],
                "lon": je["lon"],
                "phantom_lat": np.nan,
                "phantom_lon": np.nan,
                "airport": geo.nearest_airport(je["lat"], je["lon"]),
                "aircraft_count": int(je["aircraft_max"]),
                "min_nic": float(je["nic_min"]),
                "nic_high_throughout": False,
                "score": float(je["share_max"] * je["cells"]),
            }
        )
    ev = pd.DataFrame(rows, columns=[c for c in EVENT_COLS if c != "event_id"])
    ev = ev.sort_values("start").reset_index(drop=True)
    ev.insert(0, "event_id", [f"{s:%Y%m%d%H%M}-{i}" for i, s in enumerate(ev["start"])])
    return ev
