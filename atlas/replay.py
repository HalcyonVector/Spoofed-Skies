"""Build the opening replay and the map backdrop for the atlas.

    python -m atlas.replay

Writes
    site/replay.json   one evening over Delhi (2 Nov 2025): every airborne track, thinned and
                       stripped of identity, with the fixes that sat on the false point marked
    site/traffic.webp  where aircraft were received, one day a week over the whole period

Tracks carry no address, registration, type or callsign, and times are rounded to 10 seconds.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from PIL import Image

import geo
from atlas.build import VIEW

SITE = Path("site")
DAY = "2025-11-02"
START, END = f"{DAY} 12:00", f"{DAY} 20:30"
BOX = (26.6, 31.4, 73.6, 81.4)           # south, north, west, east
POINT_KM, POINT_GS = 8.0, 130.0          # on the false loop: this near its centre, and this slow
EDGE_S = 120
STEP_TRUE, STEP_FALSE = 60, 10           # seconds between kept fixes
MAX_LINK_S = 240                         # a longer silence breaks the line
GRID = 0.02


def thin(t: np.ndarray, false: np.ndarray) -> np.ndarray:
    """Keep a fix when enough time has passed, and always at a change between true and false."""
    keep, last = np.zeros(len(t), bool), -1e9
    for i in range(len(t)):
        edge = (i and false[i] != false[i - 1]) or (i + 1 < len(t) and (false[i] != false[i + 1] or t[i + 1] - t[i] > MAX_LINK_S))
        if edge or t[i] - last >= (STEP_FALSE if false[i] else STEP_TRUE):
            keep[i], last = True, t[i]
    return keep


def replay(con) -> dict:
    ph = pd.read_parquet("data/derived/all_phantoms.parquet")
    ph = ph[(ph["day"].astype(str) == DAY) & ph["lat"].between(*BOX[:2]) & ph["lon"].between(*BOX[2:])]
    spot = ph.loc[ph["aircraft"].idxmax()]
    s, n, w, e = BOX
    d = con.execute(
        f"""select hex, epoch(ts) - epoch(timestamptz '{START}+00') t, lat, lon, gs
            from 'data/points/date={DAY}/points.parquet'
            where not ground and ts >= '{START}+00' and ts < '{END}+00'
              and lat between {s} and {n} and lon between {w} and {e}
              and src like 'ads%' order by hex, ts""").df()
    near = geo.haversine_km(d["lat"], d["lon"], spot["lat"], spot["lon"]) < POINT_KM
    slow = near & (d.groupby("hex")["gs"].ffill() < POINT_GS)
    # in the first and last seconds the position is already false while the speed is still the real one
    t_slow = d["t"].where(slow)
    by = t_slow.groupby(d["hex"])
    d["false"] = slow | (near & ((d["t"] - by.ffill() < EDGE_S) | (by.bfill() - d["t"] < EDGE_S)))
    tracks, caught = [], 0
    victims = set(spot["hexes"].split(","))
    for hx, g in d.groupby("hex", sort=False):
        f = g["false"].to_numpy() & (hx in victims)
        k = thin(g["t"].to_numpy(), f)
        if k.sum() < 2:
            continue
        g, f = g[k], f[k]
        caught += bool(f.any())
        tracks.append((g["t"].iloc[0], [np.round(g["t"] / 10).astype(int).tolist(), np.round((g["lat"] - s) * 2000).astype(int).tolist(),
                                        np.round((g["lon"] - w) * 2000).astype(int).tolist(), "".join("1" if x else "0" for x in f)]))
    tracks = [x for _, x in sorted(tracks, key=lambda x: x[0])]
    # time and position as steps from the previous fix, to keep the file small
    for x in tracks:
        for j in range(3):
            x[j] = [x[j][0], *np.diff(x[j]).tolist()]
    return {"day": DAY, "start_utc": START[-5:], "seconds": int((pd.Timestamp(END) - pd.Timestamp(START)).total_seconds()), "box": BOX,
            "max_link": MAX_LINK_S, "point": [round(float(spot["lat"]), 4), round(float(spot["lon"]), 4)],
            "aircraft": int(spot["aircraft"]), "drawn": caught, "tracks": tracks}


def traffic(con) -> Image.Image:
    """Aircraft per grid square (one count per aircraft and day), log scaled, as opacity."""
    s, n, w, e = VIEW
    files = sorted(str(p).replace("\\", "/") for p in Path("data/points").glob("date=*/points.parquet"))[::7]
    ny, nx = round((n - s) / GRID), round((e - w) / GRID)
    total = np.zeros((ny, nx))
    for f in files:
        q = con.execute(
            f"""select floor((lat - {s}) / {GRID})::int y, floor((lon - {w}) / {GRID})::int x, count(distinct hex) c
                from '{f}' where not ground and gs > 130 and lat >= {s} and lat < {n} and lon >= {w} and lon < {e}
                group by 1, 2""").df()
        total[q["y"].clip(0, ny - 1), q["x"].clip(0, nx - 1)] += q["c"]
    v = np.log1p(total)
    v = np.clip(v / np.quantile(v[v > 0], 0.995), 0, 1) ** 1.5
    a = (v[::-1] * 255).astype(np.uint8)
    rgba = np.zeros((ny, nx, 4), np.uint8)
    rgba[..., :3] = (126, 190, 226)
    rgba[..., 3] = a
    return Image.fromarray(rgba, "RGBA")


def main() -> None:
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    r = replay(con)
    txt = json.dumps(r, separators=(",", ":"))
    assert "hex" not in txt and "reg" not in txt
    (SITE / "replay.json").write_text(txt, encoding="utf8")
    print(f"replay: {len(txt) / 1024:.0f} KB, {len(r['tracks'])} tracks, {r['drawn']} of {r['aircraft']} on the false point")
    im = traffic(con)
    im.save(SITE / "traffic.webp", quality=70, alpha_quality=70, method=6)
    print(f"traffic: {im.size}, {(SITE / 'traffic.webp').stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
