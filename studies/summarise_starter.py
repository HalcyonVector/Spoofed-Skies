"""Summarise detection over the starter set: recurring phantom sites and event counts.

    python studies/summarise_starter.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import geo  # noqa: E402

D = Path("data/derived")
SITE_KM = 5.0


def sites(ph: pd.DataFrame) -> pd.DataFrame:
    ph = ph.sort_values("day").reset_index(drop=True)
    centres, site = [], []
    for r in ph.itertuples():
        for k, (la, lo) in enumerate(centres):
            if geo.haversine_km(r.lat, r.lon, la, lo) <= SITE_KM:
                site.append(k)
                break
        else:
            centres.append((r.lat, r.lon))
            site.append(len(centres) - 1)
    ph["site"] = site
    g = ph.groupby("site").agg(
        lat=("lat", "median"), lon=("lon", "median"), days=("day", "nunique"), first=("day", "min"),
        last=("day", "max"), victims=("aircraft", "sum"), nic_high_share=("nic_high_share", "mean"),
        alt_min=("alt_min", "min"), alt_max=("alt_max", "max"))
    g["near"] = [geo.nearest_airport(a, b, 150) for a, b in zip(g["lat"], g["lon"])]
    return g.sort_values(["days", "victims"], ascending=False)


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    pd.set_option("display.max_rows", 100)
    s = pd.read_csv(D / "summary.csv")
    ev = pd.read_parquet(D / "all_events.parquet")
    ph = pd.read_parquet(D / "all_phantoms.parquet")
    print(f"days {len(s)} | flight-hours {s.flight_hours.sum():,.0f} | phantom points {len(ph)} on {ph.day.nunique()} days")
    print("events by type:", ev.type.value_counts().to_dict())
    sp = ev[ev.type.isin(["spoofing", "mixed"])]
    print(f"spoofing/mixed events with NIC >= 7 throughout: {sp.nic_high_throughout.mean():.1%} of {len(sp)}")
    print(sites(ph).round(3).to_string())
