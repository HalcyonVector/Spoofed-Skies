"""Summarise detection over the starter set: recurring phantom sites and event counts,
with each site's rate taken over the days its area was actually observed.

    python -m detect.coverage            # build the coverage model first
    python studies/summarise_starter.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import airspace  # noqa: E402
import geo  # noqa: E402
from detect import coverage  # noqa: E402

D = Path("data/derived")
SITE_KM = 5.0


def _assign(ph: pd.DataFrame) -> pd.DataFrame:
    ph = ph.sort_values("day", kind="stable").reset_index(
        drop=True
    )  # stable: places keep their numbers as days are added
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
    return ph


def sites(ph: pd.DataFrame) -> pd.DataFrame:
    ph = _assign(ph)
    g = ph.groupby("site").agg(
        lat=("lat", "median"),
        lon=("lon", "median"),
        days=("day", "nunique"),
        first=("day", "min"),
        last=("day", "max"),
        victims=("aircraft", "sum"),
        nic_high_share=("nic_high_share", "mean"),
        alt_min=("alt_min", "min"),
        alt_max=("alt_max", "max"),
    )
    g["near"] = [geo.nearest_airport(a, b, 150) for a, b in zip(g["lat"], g["lon"])]
    g["fir"] = airspace.fir_of(g["lat"], g["lon"])
    g["side"] = airspace.side(g["lat"], g["lon"])
    g["boundary_km"] = airspace.india_boundary_km(g["lat"], g["lon"]).round(1)
    return g.sort_values(["days", "victims"], ascending=False)


def victim_cells(ph: pd.DataFrame, jp: pd.DataFrame) -> dict:
    """Site -> the cells its victims were in just before being captured."""
    jp = jp.assign(day=jp["day"].astype(str)).set_index(["day", "jump_id"])
    out = {}
    for site, grp in ph.groupby("site"):
        keys = [(str(d), int(j)) for d, ids in zip(grp["day"], grp["jump_ids"]) for j in str(ids).split(",") if j]
        o = jp.loc[jp.index.intersection(keys), ["from_lat", "from_lon"]].dropna()
        la, lo = geo.cell_of(o["from_lat"].to_numpy(), o["from_lon"].to_numpy())
        out[site] = pd.DataFrame({"cell_lat": la, "cell_lon": lo})
    return out


def with_coverage(g: pd.DataFrame, ph: pd.DataFrame, cd: pd.DataFrame, jp: pd.DataFrame) -> pd.DataFrame:
    """Days the victims' airspace was observed, and the share of them with a phantom at the site."""
    hit_days = ph.groupby("site")["day"].apply(lambda s: set(map(str, s)))
    vc = victim_cells(ph, jp)
    rows = []
    for site, _r in g.iterrows():
        sd = coverage.cells_days(cd, vc[site])
        obs = set(sd.loc[sd["observed"], "day"].astype(str))
        hits = hit_days[site]
        rows.append(
            {
                "site": site,
                "observed_days": len(obs),
                "hits_observed": len(hits & obs),
                "hits_unobserved": len(hits - obs),
            }
        )
    c = pd.DataFrame(rows).set_index("site")
    c["rate"] = (c["hits_observed"] / c["observed_days"].where(c["observed_days"] > 0)).round(2)
    return g.join(c)


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    pd.set_option("display.max_rows", 100)
    s = pd.read_csv(D / "summary.csv")
    ev = pd.read_parquet(D / "all_events.parquet")
    ph = pd.read_parquet(D / "all_phantoms.parquet")
    print(
        f"days {len(s)} | flight-hours {s.flight_hours.sum():,.0f} | phantom points {len(ph)} on {ph.day.nunique()} days"
    )
    print("events by type:", ev.type.value_counts().to_dict())
    sp = ev[ev.type.isin(["spoofing", "mixed"])]
    print(f"spoofing/mixed events with NIC >= 7 throughout: {sp.nic_high_throughout.mean():.1%} of {len(sp)}")
    ph = ph.sort_values("day").reset_index(drop=True)
    g = sites(ph)
    # sites() assigns the site id in day order; recompute it on the same frame to join hit days
    ph = _assign(ph)
    cd = pd.read_parquet(D / "coverage_cell_days.parquet")
    cd["day"] = cd["day"].astype(str)
    jp = pd.read_parquet(D / "all_jumps.parquet")
    g = with_coverage(g, ph, cd, jp)
    print("\nphantom points by side:", ph.assign(side=airspace.side(ph.lat, ph.lon)).side.value_counts().to_dict())
    print("events by side and type:")
    print(ev[ev.type != "jamming"].groupby(["side", "type"]).size().to_string())
    cols = [
        "lat",
        "lon",
        "fir",
        "side",
        "boundary_km",
        "near",
        "days",
        "observed_days",
        "hits_observed",
        "hits_unobserved",
        "rate",
        "victims",
        "first",
        "last",
        "nic_high_share",
        "alt_min",
        "alt_max",
    ]
    print(g[g.days >= 2][cols].round(3).to_string())
