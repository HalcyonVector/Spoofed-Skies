"""Are there gradual drifts in the real data?

    python -m studies.drift_search

A drift leaves the aircraft's reported speed looking normal while its position is pulled steadily
off it. Candidates are model alarms with a position error of 5 to 80 km in five minutes, at a normal
speed, from aircraft the rules did not flag that day. For each one the raw reports are read again:

    steady      the error grows bit by bit (no single step holds more than a third of it)
    shared      another candidate within 60 km and an hour is pulled in a similar direction
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import geo
from detect import spoofing

D = Path("data/derived")


def check(args) -> pd.DataFrame:
    day, c = args
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'; SET threads=1")
    src = ",".join(f"'{s}'" for s in spoofing.GNSS_SOURCES)
    p = con.execute(f"""select hex, epoch(ts) - epoch(timestamptz '{day} 00:00:00+00') t, lat, lon, gs, track, nic from 'data/points/date={day}/points.parquet'
                        where not ground and src in ({src}) and hex in ({",".join(f"'{h}'" for h in set(c["hex"]))}) order by hex, t""").df()
    rows = []
    for r in c.itertuples():
        g = p[(p["hex"] == r.hex) & p["t"].between(r.start - 330, r.end + 30)].ffill()
        if len(g) < 6:
            continue
        dt = np.diff(g["t"])
        gs, tr = g["gs"].to_numpy(float), np.radians(g["track"].to_numpy(float))
        vx, vy = gs * np.sin(tr) * geo.KM_PER_NM / 3600, gs * np.cos(tr) * geo.KM_PER_NM / 3600
        ex = np.diff(g["lon"]) * 111.195 * np.cos(np.radians(r.lat)) - (vx[1:] + vx[:-1]) / 2 * dt
        ey = np.diff(g["lat"]) * 111.195 - (vy[1:] + vy[:-1]) / 2 * dt
        step, net = np.hypot(ex, ey), float(np.hypot(np.nansum(ex), np.nansum(ey)))
        if not np.isfinite(step).any():
            continue
        # a turn during a silence also looks like an error, so silences over 30 s must not carry it
        rows.append(
            (
                day,
                r.hex,
                r.start,
                r.lat,
                r.lon,
                r.alt,
                r.gs,
                net,
                np.nanmax(step),
                net / max(np.nansum(step), 0.01),
                np.nansum(step[dt > 30]),
                float(np.degrees(np.arctan2(np.nansum(ex), np.nansum(ey)))),
                g["nic"].median(),
                g["t"].iloc[-1] - g["t"].iloc[0],
            )
        )
    return pd.DataFrame(
        rows,
        columns=[
            "day",
            "hex",
            "start",
            "lat",
            "lon",
            "alt",
            "gs",
            "net_km",
            "max_step_km",
            "straightness",
            "in_gaps_km",
            "bearing",
            "nic",
            "secs",
        ],
    )


def main() -> None:
    a = pd.read_parquet(D / "model_alarms.parquet")
    jp = pd.read_parquet(D / "all_jumps.parquet", columns=["hex", "day"]).drop_duplicates()
    jp["day"] = jp["day"].astype(str)
    a = a.merge(jp.assign(rule=True), how="left", on=["hex", "day"])
    c = a[a["rule"].isna() & a["gs"].gt(230) & a["res_km"].between(5, 80)]
    print(len(a), "alarms,", a["rule"].isna().sum(), "from aircraft the rules never flagged,", len(c), "candidates")
    with ProcessPoolExecutor(5) as ex:
        r = pd.concat(ex.map(check, list(c.groupby("day")), chunksize=8), ignore_index=True)
    num = [x for x in r.columns if x not in ("day", "hex")]
    r[num] = r[num].apply(pd.to_numeric, errors="coerce").astype(float)
    r["steady"] = (
        (r["net_km"] >= 5)
        & (r["max_step_km"] <= r["net_km"] / 3)
        & (r["straightness"] >= 0.8)
        & (r["in_gaps_km"] <= r["net_km"] / 4)
    )
    s = r[r["steady"]].reset_index(drop=True)
    s["shared"] = [
        bool(
            (
                (s["day"] == x.day)
                & (s["hex"] != x.hex)
                & ((s["start"] - x.start).abs() < 3600)
                & (geo.haversine_km(s["lat"], s["lon"], x.lat, x.lon) < 60)
                & (geo.angle_diff(s["bearing"], x.bearing) < 45)
            ).any()
        )
        for x in s.itertuples()
    ]
    s.to_parquet(D / "drift_candidates.parquet", index=False)
    print(len(r), "checked,", len(s), "steady,", int(s["shared"].sum()), "shared")
    with pd.option_context("display.width", 220, "display.max_columns", 30, "display.max_rows", 80):
        print(
            s.drop(columns="hex")
            .sort_values(["shared", "day", "start"], ascending=[False, True, True])
            .round(2)
            .head(60)
            .to_string()
        )


if __name__ == "__main__":
    main()
