"""Numbers used to compare the findings with reports from outside the project.

    python -m studies.outside_checks        # writes site/checks.json

1. Delhi: share of aircraft within 60 nautical miles of the airport that sent a poor GPS quality
   score (NIC below 7), per day. Airlines described about a week of severe spoofing, published on
   6 and 7 November 2025.
2. Myanmar, 1 March 2025: aircraft per false position, to set against figure 6 of Lo et al. 2026.
3. Western border: size and speed of the false circles, to set against section 3.3 of the same paper.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import geo
from atlas.build import artefact, describe, region_of

AIRPORT, RADIUS_KM = (28.556, 77.100), 60 * 1.852
FIRST, LAST = "2025-10-01", "2025-11-30"
WEEK = ("2025-10-30", "2025-11-05")
OUT = Path("site/checks.json")


def delhi(con, first: str, last: str) -> pd.DataFrame:
    rows = []
    for day in pd.date_range(first, last).strftime("%Y-%m-%d"):
        d = con.execute(
            f"""select hex, lat, lon, nic from 'data/points/date={day}/points.parquet'
                where not ground and src like 'ads%' and abs(lat - {AIRPORT[0]}) < 1.1 and abs(lon - {AIRPORT[1]}) < 1.3"""
        ).df()
        d = d[geo.haversine_km(d["lat"], d["lon"], *AIRPORT) < RADIUS_KM]
        rows.append([day, d["hex"].nunique(), d.loc[d["nic"] < 7, "hex"].nunique()])
    r = pd.DataFrame(rows, columns=["day", "aircraft", "poor"])
    return r.assign(share=r["poor"] / r["aircraft"])


def circle(con, spot) -> tuple[float, float] | None:
    """Median diameter in metres and speed in km/h of what the aircraft appeared to fly."""
    d = con.execute(
        f"""select lat, lon, gs from 'data/points/date={spot["day"]}/points.parquet'
            where not ground and gs < 130 and hex in (select unnest(?))""",
        [spot["hexes"].split(",")],
    ).df()
    d = d[geo.haversine_km(d["lat"], d["lon"], spot["lat"], spot["lon"]) < 1.5]
    if len(d) < 30:
        return None
    r = geo.haversine_km(d["lat"], d["lon"], d["lat"].median(), d["lon"].median())
    return 2000 * float(np.median(r)), 1.852 * float(d["gs"].median())


def main() -> None:
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    ph = pd.read_parquet("data/derived/all_phantoms.parquet")
    ph = ph[~artefact(ph)].assign(region=lambda x: region_of(x))

    q = delhi(con, FIRST, LAST)
    in_week = q["day"].between(*WEEK)
    print(
        f"Delhi, poor quality: {q[in_week]['share'].min():.1%} to {q[in_week]['share'].max():.1%} in the week, "
        f"other days median {q[~in_week]['share'].median():.1%}, highest {q[~in_week]['share'].max():.1%}"
    )
    ev = pd.read_parquet("data/derived/all_events.parquet")
    ev = ev[(ev["type"] == "jamming") & ev["day"].astype(str).between("2026-01-01", "2026-02-28")]
    print(
        "Jamming events within 60 NM of Delhi, January and February 2026:",
        int((geo.haversine_km(ev["lat"], ev["lon"], *AIRPORT) < RADIUS_KM).sum()),
    )

    for title, some in [
        ("Myanmar, 1 March 2025", ph[(ph["day"] == "2025-03-01") & ph["region"].eq("myanmar")]),
        ("Western border, 12 December 2026", ph[(ph["day"] == "2026-12-12") & ph["region"].eq("west")]),
        ("Western border, winter 2023-24", ph[(ph["day"] < "2024-03-01") & ph["region"].eq("west")]),
    ]:
        print(title)
        for (_lat, _lon), g in some.groupby([some["lat"].round(1), some["lon"].round(1)]):
            c = [x for x in (circle(con, s) for _, s in g.iterrows()) if x]
            n = len(set(",".join(g["hexes"]).split(",")))
            size = (
                f"{np.median([x[0] for x in c]):.0f} m at {np.median([x[1] for x in c]):.0f} km/h"
                if c
                else "too few reports"
            )
            print(
                f"  {describe(g['lat'].median(), g['lon'].median())}: {n} aircraft on {g['day'].nunique()} days, {size}"
            )

    OUT.write_text(
        json.dumps(
            {
                "week": WEEK,
                "days": q["day"].tolist(),
                "share": q["share"].round(4).tolist(),
                "poor": q["poor"].tolist(),
                "aircraft": q["aircraft"].tolist(),
            },
            separators=(",", ":"),
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    main()
