"""Build the opening replays and the map backdrop for the atlas.

    python -m atlas.replay                      # the Delhi replay and the backdrop
    python -m atlas.replay latest 2026-12-12    # the largest case of one day, run every night

Writes
    site/replay.json   one evening over Delhi (2 Nov 2025): every airborne track, thinned and
                       stripped of identity, with the fixes that sat on the false point marked
    data/derived/replay-latest.json   the same for the newest day with a case worth showing
    site/traffic.webp  where aircraft were received, one day a week over the whole period

Tracks carry no address, registration, type or callsign, and times are rounded to 10 seconds.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from PIL import Image

import geo
from atlas.build import PLACES, VIEW

SITE = Path("site")
LATEST = Path("data/derived/replay-latest.json")
DAY = "2025-11-02"
WINDOW = (f"{DAY} 12:00", f"{DAY} 20:30")
BOX = (26.6, 31.4, 73.6, 81.4)  # south, north, west, east
AROUND = (-2.5, 2.3, -4.0, 3.8)  # the same frame, relative to any false point
MIN_AIRCRAFT = 8  # fewer than this is not worth a replay
LEAD, TAIL = pd.Timedelta(minutes=40), pd.Timedelta(minutes=20)
TOWNS = PLACES | {
    "Ludhiana": (30.901, 75.857),
    "Jalandhar": (31.326, 75.576),
    "Bathinda": (30.211, 74.945),
    "Chandigarh": (30.733, 76.779),
    "Patiala": (30.340, 76.387),
    "Hisar": (29.149, 75.722),
    "Bikaner": (28.022, 73.312),
    "Jaisalmer": (26.916, 70.908),
    "Jaipur": (26.912, 75.787),
    "Agra": (27.177, 78.008),
    "Dehradun": (30.316, 78.032),
    "Lucknow": (26.847, 80.947),
    "Varanasi": (25.318, 82.973),
    "Patna": (25.594, 85.138),
    "Siliguri": (26.727, 88.395),
    "Nagpur": (21.146, 79.088),
    "Bhopal": (23.260, 77.413),
    "Indore": (22.720, 75.858),
    "Pune": (18.520, 73.857),
    "Bhuj": (23.242, 69.667),
    "Rajkot": (22.304, 70.802),
    "Visakhapatnam": (17.687, 83.219),
    "Kochi": (9.931, 76.267),
    "Madurai": (9.925, 78.120),
    "Leh": (34.153, 77.577),
    "Shillong": (25.579, 91.894),
    "Agartala": (23.831, 91.287),
}
WINDS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]
POINT_KM, POINT_GS = 8.0, 130.0  # on the false loop: this near its centre, and this slow
EDGE_S = 120
STEP_TRUE, STEP_FALSE = 60, 10  # seconds between kept fixes
MAX_LINK_S = 240  # a longer silence breaks the line
GRID = 0.02
SCALE = 20000  # position steps per degree, about 5 m


def thin(t: np.ndarray, false: np.ndarray) -> np.ndarray:
    """Keep a fix when enough time has passed, and always at a change between true and false."""
    keep, last = np.zeros(len(t), bool), -1e9
    for i in range(len(t)):
        edge = (i and false[i] != false[i - 1]) or (
            i + 1 < len(t) and (false[i] != false[i + 1] or t[i + 1] - t[i] > MAX_LINK_S)
        )
        if edge or t[i] - last >= (STEP_FALSE if false[i] else STEP_TRUE):
            keep[i], last = True, t[i]
    return keep


def where(lat: float, lon: float) -> str:
    name, d = min(((n, float(geo.haversine_km(lat, lon, *p))) for n, p in TOWNS.items()), key=lambda x: x[1])
    if d < 5:
        return f"at {name}"
    return f"{d:.0f} km {WINDS[int((float(geo.bearing_deg(*TOWNS[name], lat, lon)) + 22.5) // 45) % 8]} of {name}"


def largest(ph: pd.DataFrame, day: str):
    """The false position with the most aircraft that day, in India or at its boundary. None if all are small."""
    ph = ph[(ph["day"].astype(str) == day) & ph["side"].isin(["india", "border"]) & (ph["aircraft"] >= MIN_AIRCRAFT)]
    return ph.loc[ph["aircraft"].idxmax()] if len(ph) else None


def days_before(ph: pd.DataFrame, spot) -> int:
    """Earlier days with a false position within 5 km of this one."""
    old = ph[ph["day"].astype(str) < str(spot["day"])]
    return int(old.loc[geo.haversine_km(old["lat"], old["lon"], spot["lat"], spot["lon"]) < 5, "day"].nunique())


def boundary(box) -> list:
    """Edges of the neighbouring airspace regions that cross the frame."""
    s, n, w, e = box
    out = []
    for f in json.loads((SITE / "data.json").read_text(encoding="utf8"))["firs"]:
        for ring in [] if f["india"] else f["rings"]:
            run = []
            for a, o in [*ring, ring[0]]:
                if s - 1 < a < n + 1 and w - 1 < o < e + 1:
                    run.append([a, o])
                else:
                    out.append(run)
                    run = []
            out.append(run)
    return [x for x in out if len(x) > 1]


def replay(con, spot, ph: pd.DataFrame, box=None, window=None) -> dict:
    day = str(spot["day"])
    if window is None:
        lo, hi = pd.Timestamp(day, tz="UTC"), pd.Timestamp(day, tz="UTC") + pd.Timedelta(days=1)
        window = [x.strftime("%Y-%m-%d %H:%M") for x in (max(lo, spot["start"] - LEAD), min(hi, spot["end"] + TAIL))]
    start, end = window
    box = box or tuple(
        round(float(c) + a, 2) for c, a in zip((spot["lat"], spot["lat"], spot["lon"], spot["lon"]), AROUND)
    )
    s, n, w, e = box
    d = con.execute(
        f"""select hex, epoch(ts) - epoch(timestamptz '{start}+00') t, lat, lon, gs
            from 'data/points/date={day}/points.parquet'
            where not ground and ts >= '{start}+00' and ts < '{end}+00'
              and lat between {s} and {n} and lon between {w} and {e}
              and src like 'ads%' order by hex, ts"""
    ).df()
    near = geo.haversine_km(d["lat"], d["lon"], spot["lat"], spot["lon"]) < POINT_KM
    slow = near & (d.groupby("hex")["gs"].ffill() < POINT_GS)
    # in the first and last seconds the position is already false while the speed is still the real one
    t_slow = d["t"].where(slow)
    by = t_slow.groupby(d["hex"])
    d["false"] = slow | (near & ((d["t"] - by.ffill() < EDGE_S) | (by.bfill() - d["t"] < EDGE_S)))
    tracks, caught, spread = [], 0, []
    victims = set(spot["hexes"].split(","))
    for hx, g in d.groupby("hex", sort=False):
        f = g["false"].to_numpy() & (hx in victims)
        k = thin(g["t"].to_numpy(), f)
        if k.sum() < 2:
            continue
        g, f = g[k], f[k]
        caught += bool(f.any())
        spread += geo.haversine_km(g["lat"][f], g["lon"][f], spot["lat"], spot["lon"]).tolist()
        tracks.append(
            (
                g["t"].iloc[0],
                [
                    np.round(g["t"] / 10).astype(int).tolist(),
                    np.round((g["lat"] - s) * SCALE).astype(int).tolist(),
                    np.round((g["lon"] - w) * SCALE).astype(int).tolist(),
                    "".join("1" if x else "0" for x in f),
                ],
            )
        )
    tracks = [x for _, x in sorted(tracks, key=lambda x: x[0])]
    # time and position as steps from the previous fix, to keep the file small
    for x in tracks:
        for j in range(3):
            x[j] = [x[j][0], *np.diff(x[j]).tolist()]
    india = spot["start"].tz_convert("Asia/Kolkata")
    return {
        "day": india.strftime("%Y-%m-%d"),
        "hour": india.hour,
        "start_utc": start[-5:],
        "seconds": int((pd.Timestamp(end) - pd.Timestamp(start)).total_seconds()),
        "box": box,
        "scale": SCALE,
        "max_link": MAX_LINK_S,
        "point": [round(float(spot["lat"]), 4), round(float(spot["lon"]), 4)],
        "radius_km": round(max(0.3, float(np.quantile(spread, 0.97)) * 1.35), 2),
        "where": where(spot["lat"], spot["lon"]),
        "side": spot["side"],
        "days_before": days_before(ph, spot),
        "boundary": boundary(box),
        "places": {k: v for k, v in TOWNS.items() if s < v[0] < n and w < v[1] < e},
        "aircraft": int(spot["aircraft"]),
        "drawn": caught,
        "tracks": tracks,
    }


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
                group by 1, 2"""
        ).df()
        total[q["y"].clip(0, ny - 1), q["x"].clip(0, nx - 1)] += q["c"]
    v = np.log1p(total)
    v = np.clip(v / np.quantile(v[v > 0], 0.995), 0, 1) ** 1.5
    a = (v[::-1] * 255).astype(np.uint8)
    rgba = np.zeros((ny, nx, 4), np.uint8)
    rgba[..., :3] = (126, 190, 226)
    rgba[..., 3] = a
    return Image.fromarray(rgba, "RGBA")


def save(r: dict, path: Path) -> None:
    txt = json.dumps(r, separators=(",", ":"))
    assert "hex" not in txt and "reg" not in txt
    path.write_text(txt, encoding="utf8")
    print(
        f"{path}: {len(txt) / 1024:.0f} KB, {len(r['tracks'])} tracks, {r['drawn']} of {r['aircraft']} on the false point, {r['where']}"
    )


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    ph = pd.read_parquet("data/derived/all_phantoms.parquet")
    if argv[:1] == ["latest"]:
        spot = largest(ph, argv[1])
        if spot is None:
            print(f"{argv[1]}: no case with {MIN_AIRCRAFT} aircraft, the earlier replay stays")
        elif LATEST.exists() and json.loads(LATEST.read_text(encoding="utf8")).get("utc_day", "") > argv[1]:
            print(f"{argv[1]}: a newer replay is already there")
        else:
            save(replay(con, spot, ph) | {"utc_day": argv[1]}, LATEST)
        return
    save(replay(con, largest(ph, DAY), ph, BOX, WINDOW), SITE / "replay.json")
    im = traffic(con)
    im.save(SITE / "traffic.webp", quality=70, alpha_quality=70, method=6)
    print(f"traffic: {im.size}, {(SITE / 'traffic.webp').stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
