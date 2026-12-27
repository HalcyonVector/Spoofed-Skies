"""Jamming detector: share of aircraft with degraded NIC per cell per hour.

Mirrors the convention of public interference maps (gpsjam-style): an aircraft
counts as degraded in a cell-hour when its median NIC there is below 7, the
share is taken over aircraft that reported any NIC, and a cell-hour needs at
least MIN_AIRCRAFT aircraft to be rated at all. Levels: low < 2%, medium 2-10%,
high > 10%.

Two guards against noise, found on real data (5 Nov 2025): aircraft whose NIC
is low for most of the day are dropped (old or faulty avionics, not
interference), and a flag needs at least MIN_DEGRADED degraded aircraft, since
one aircraft in a five-aircraft cell is already 20%.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import geo

NIC_BAD = 7
MIN_AIRCRAFT = 5
MIN_DEGRADED = 2
CHRONIC_SHARE = 0.8  # aircraft with NIC < 7 on this share of its fixes all day
MEDIUM, HIGH = 0.02, 0.10


def chronic_low_nic(points: pd.DataFrame) -> set:
    p = points[points["nic"].notna()]
    low = (p["nic"].astype(float) < NIC_BAD).groupby(p["hex"]).mean()
    return set(low[low >= CHRONIC_SHARE].index)


def aircraft_cell_hours(points: pd.DataFrame) -> pd.DataFrame:
    p = points[points["nic"].notna() & ~points["ground"]]
    p = p[geo.in_box(p["lat"], p["lon"]) & ~p["hex"].isin(chronic_low_nic(points))]
    clat, clon = geo.cell_of(p["lat"].to_numpy(), p["lon"].to_numpy())
    t = pd.DataFrame(
        {
            "hour": p["ts"].dt.floor("h").to_numpy(),
            "cell_lat": clat,
            "cell_lon": clon,
            "hex": p["hex"].to_numpy(),
            "nic": p["nic"].astype(float).to_numpy(),
        }
    )
    g = t.groupby(["hour", "cell_lat", "cell_lon", "hex"], observed=True)["nic"]
    a = g.agg(nic_median="median", nic_min="min").reset_index()
    a["hour"] = pd.to_datetime(a["hour"], utc=True)
    a["degraded"] = a["nic_median"] < NIC_BAD
    return a


def cell_hours(points: pd.DataFrame) -> pd.DataFrame:
    a = aircraft_cell_hours(points)
    g = a.groupby(["hour", "cell_lat", "cell_lon"], observed=True)
    c = g.agg(aircraft=("hex", "nunique"), degraded=("degraded", "sum"), nic_min=("nic_min", "min")).reset_index()
    c["share"] = c["degraded"] / c["aircraft"]
    c["rated"] = c["aircraft"] >= MIN_AIRCRAFT
    c["level"] = np.select([~c["rated"], c["share"] > HIGH, c["share"] >= MEDIUM], ["unrated", "high", "medium"], "low")
    c["flagged"] = c["rated"] & (c["share"] >= MEDIUM) & (c["degraded"] >= MIN_DEGRADED)
    return c


def events(cells: pd.DataFrame) -> pd.DataFrame:
    """Merge flagged cell-hours that touch in space (8-neighbour) and time (adjacent hours)."""
    f = cells[cells["flagged"]].reset_index(drop=True)
    if f.empty:
        return pd.DataFrame(columns=["start", "end", "lat", "lon", "cells", "aircraft_max", "share_max", "nic_min"])
    key = {(r.hour, round(r.cell_lat, 2), round(r.cell_lon, 2)): i for i, r in enumerate(f.itertuples())}
    parent = list(range(len(f)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    step, hour = geo.CELL_DEG, pd.Timedelta(hours=1)
    for (h, la, lo), i in key.items():
        for dh in (pd.Timedelta(0), hour):
            for dla in (-step, 0, step):
                for dlo in (-step, 0, step):
                    j = key.get((h + dh, round(la + dla, 2), round(lo + dlo, 2)))
                    if j is not None and j != i:
                        parent[find(i)] = find(j)
    f["group"] = [find(i) for i in range(len(f))]
    w = f.assign(wlat=(f["cell_lat"] + step / 2) * f["aircraft"], wlon=(f["cell_lon"] + step / 2) * f["aircraft"])
    g = w.groupby("group")
    ev = g.agg(
        start=("hour", "min"),
        end=("hour", "max"),
        cells=("hour", "size"),
        aircraft_max=("aircraft", "max"),
        share_max=("share", "max"),
        nic_min=("nic_min", "min"),
        wlat=("wlat", "sum"),
        wlon=("wlon", "sum"),
        n=("aircraft", "sum"),
    ).reset_index(drop=True)
    ev["end"] = ev["end"] + hour
    ev["lat"], ev["lon"] = ev["wlat"] / ev["n"], ev["wlon"] / ev["n"]
    return ev.drop(columns=["wlat", "wlon", "n"]).sort_values("start").reset_index(drop=True)
