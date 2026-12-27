"""Build the atlas data file: aggregates only, no aircraft identifiers.

    python -m atlas.build        # writes site/data.json

Needs the derived tables from detect.batch, detect.coverage and studies.border_trend.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import geo  # noqa: E402
from studies.border_trend import LAT, LON, MIN_AC_HOURS  # noqa: E402
from studies.summarise_starter import _assign, sites, with_coverage  # noqa: E402

D, OUT = Path("data/derived"), Path("site/data.json")
COAST = Path("data/ref/ne_50m_coastline.geojson")  # Natural Earth, public domain
VIEW = (5.0, 38.0, 66.0, 100.5)  # south, north, west, east

# Places used only to describe where a false position sits
PLACES = {
    "Pathankot": (32.274, 75.652),
    "Jammu": (32.733, 74.864),
    "Amritsar": (31.634, 74.872),
    "Firozpur": (30.925, 74.613),
    "Fazilka": (30.403, 74.028),
    "Sri Ganganagar": (29.910, 73.877),
    "Anupgarh": (29.191, 73.208),
    "Gurdaspur": (32.041, 75.403),
    "Delhi": (28.614, 77.209),
    "Meerut": (28.984, 77.706),
    "Hyderabad": (17.385, 78.487),
    "Imphal": (24.817, 93.937),
    "Lahore": (31.549, 74.344),
    "Sialkot": (32.492, 74.531),
    "Yangon": (16.840, 96.173),
    "Mandalay": (21.959, 96.089),
    "Naypyidaw": (19.763, 96.079),
    "Mawlamyine": (16.491, 97.628),
    "Dawei": (14.082, 98.194),
    "Hpa-An": (16.889, 97.634),
    "Bangkok": (13.756, 100.502),
    "Kolkata": (22.573, 88.364),
    "Mumbai": (19.076, 72.878),
    "Bengaluru": (12.972, 77.594),
    "Chennai": (13.083, 80.270),
    "Dhaka": (23.810, 90.413),
    "Colombo": (6.927, 79.861),
    "Jodhpur": (26.239, 73.024),
    "Ahmedabad": (23.023, 72.571),
    "Srinagar": (34.084, 74.797),
    "Belgaum": (15.850, 74.498),
    "Goa": (15.491, 73.828),
    "Guwahati": (26.145, 91.736),
}
LABELLED = ["Delhi", "Mumbai", "Kolkata", "Chennai", "Hyderabad", "Amritsar", "Yangon", "Mandalay", "Dhaka", "Colombo"]
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def describe(lat: float, lon: float) -> str:
    name, d = min(((n, float(geo.haversine_km(lat, lon, *p))) for n, p in PLACES.items()), key=lambda x: x[1])
    if d < 5:
        return f"At {name}"
    b = float(geo.bearing_deg(*PLACES[name], lat, lon))
    return f"{d:.0f} km {COMPASS[int((b + 22.5) // 45) % 8]} of {name}"


def region_of(ph: pd.DataFrame) -> pd.Series:
    west = ph["side"].isin(["border", "india"]) & ph["lat"].between(*LAT) & ph["lon"].between(*LON)
    return pd.Series(
        np.select(
            [
                west,
                geo.haversine_km(ph["lat"], ph["lon"], 28.9, 77.4) < 80,
                geo.haversine_km(ph["lat"], ph["lon"], *PLACES["Hyderabad"]) < 60,
                ph["fir"].eq("VYYF"),
            ],
            ["west", "delhi", "hyderabad", "myanmar"],
            "other",
        ),
        index=ph.index,
    )


def artefact(ph: pd.DataFrame) -> pd.Series:
    """Landing aircraft whose previous fix was wrong: jumps only, nobody held at the spot,
    NIC healthy throughout. Found at Hyderabad, 27 Feb to 1 Mar 2025 (normal approach speeds)."""
    return ph["kinds"].str.fullmatch(r"jump:\d+") & ph["frozen_share"].eq(0) & ph["nic_high_share"].ge(0.8)


def drop_events(ev: pd.DataFrame, bad: pd.DataFrame) -> pd.DataFrame:
    """Leave out the events that came from excluded false positions."""
    known = set(zip(bad["day"].astype(str), bad["lat"].round(3), bad["lon"].round(3)))
    return ev[
        [k not in known for k in zip(ev["day"].astype(str), ev["phantom_lat"].round(3), ev["phantom_lon"].round(3))]
    ].copy()


def coastline() -> list:
    s, n, w, e = VIEW
    out = []
    for f in json.loads(COAST.read_text(encoding="utf8"))["features"]:
        g = f["geometry"]
        for line in [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]:
            seg = []
            for lo, la in line:
                if w - 1 <= lo <= e + 1 and s - 1 <= la <= n + 1:
                    seg.append([round(la, 2), round(lo, 2)])
                elif seg:
                    out.append(seg)
                    seg = []
            if seg:
                out.append(seg)
    return [x for x in out if len(x) > 1]


def fir_lines() -> list:
    g = json.loads(Path("reference/firs.geojson").read_text(encoding="utf8"))
    out = []
    for f in g["features"]:
        polys = [f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"]
        out.append(
            {
                "id": f["properties"]["id"],
                "name": f["properties"]["name"],
                "india": f["properties"]["state"] == "India",
                "rings": [[[round(y, 2), round(x, 2)] for x, y in p[0]] for p in polys],
            }
        )
    return out


def main() -> None:
    ev = pd.read_parquet(D / "all_events.parquet")
    ph = pd.read_parquet(D / "all_phantoms.parquet")
    bad = artefact(ph)
    ev = drop_events(ev, ph[bad])
    ph = _assign(ph[~bad])
    ph["day"] = ph["day"].astype(str)
    cd = pd.read_parquet(D / "coverage_cell_days.parquet")
    cd["day"] = cd["day"].astype(str)
    dens = pd.read_parquet(D / "border_density.parquet").set_index("day")["ac_hours"]
    summary = pd.read_csv(D / "summary.csv")
    days = sorted(summary["day"].astype(str))
    allday = [d.strftime("%Y-%m-%d") for d in pd.date_range(days[0], days[-1])]
    di = {d: i for i, d in enumerate(allday)}
    ph["region"] = region_of(ph)

    g = with_coverage(sites(ph.drop(columns="site")), ph, cd, pd.read_parquet(D / "all_jumps.parquet"))
    active = ph.groupby("site")["day"].apply(lambda s: sorted({di[d] for d in s}))
    reg = ph.groupby("site")["region"].agg(lambda s: s.mode()[0])
    rows = []
    for k, r in g[g["days"] >= 2].iterrows():
        rows.append(
            {
                "id": int(k),
                "name": describe(r["lat"], r["lon"]),
                "lat": round(r["lat"], 3),
                "lon": round(r["lon"], 3),
                "fir": r["fir"],
                "side": r["side"],
                "region": reg[k],
                "days": int(r["days"]),
                "observed": int(r["observed_days"]),
                "hits": int(r["hits_observed"]),
                "rate": None if r["observed_days"] < 100 else float(r["rate"]),
                "captures": int(r["victims"]),
                "first": str(r["first"]),
                "last": str(r["last"]),
                "active": active[k],
            }
        )

    have = set(days)
    lanes = {}
    for name in ("west", "delhi", "hyderabad", "myanmar"):
        hit = set(ph.loc[ph["region"] == name, "day"])
        # 0 no archive, 1 no phantom and coverage not enough to say, 2 covered and none found, 3 phantom
        if name == "west":
            ok = {d for d in days if dens.get(d, 0) >= MIN_AC_HOURS}
        else:
            fir = {"delhi": "VIDF", "hyderabad": "VOMF", "myanmar": "VYYF"}[name]
            centre = {"delhi": (28.9, 77.4), "hyderabad": PLACES["Hyderabad"], "myanmar": (17.0, 97.0)}[name]
            near = cd[(geo.haversine_km(cd["lat_c"], cd["lon_c"], *centre) < 100) & (cd["fir"] == fir)]
            t = near.groupby("day")[["seen", "expected"]].sum()
            ok = set(t.index[t["seen"] / t["expected"] >= 0.5]) if name != "myanmar" else set()
        lanes[name] = "".join("3" if d in hit else "0" if d not in have else "2" if d in ok else "1" for d in allday)

    ev["month"] = pd.to_datetime(ev["day"].astype(str)).dt.strftime("%Y-%m")
    months = sorted({d[:7] for d in allday})
    monthly = {
        t: ev[ev["type"] == t].groupby("month").size().reindex(months, fill_value=0).tolist()
        for t in ("jamming", "mixed", "spoofing")
    }

    tr = pd.read_parquet(D / "border_trend.parquet")
    trend = json.loads((D / "border_trend_summary.json").read_text())
    n_hit = {k: v.count("3") for k, v in lanes.items()}
    nov = sum(1 for d in set(ph.loc[ph["region"] == "delhi", "day"]) if "2025-10-25" <= d <= "2025-11-15")
    lull_text = (
        "Fewer turned up in August and September 2026, but receivers covered too little of the border then "
        "to call it a drop."
    )
    else_text = (
        f"Around Delhi and Meerut, false positions appeared on {n_hit['delhi']} days, {nov} of them between late October and "
        f"mid-November 2025. Around Hyderabad they come back for a few days at a time, {n_hit['hyderabad']} in all. In Myanmar "
        f"they were found on {n_hit['myanmar']} days, but receivers there are too sparse to say what happened on the rest."
    )
    trust = {r["region"]: r for r in json.loads((D / "false_confidence.json").read_text())}
    trust = {
        k: {x: trust[k][x] for x in ("aircraft", "positions", "mostly_good", "lo", "hi")}
        for k in ("delhi", "west", "hyderabad", "myanmar", "all")
    }
    out = {
        "start": days[0],
        "end": days[-1],
        "days": len(days),
        "missing": sorted(set(allday) - have),
        "flight_hours": int(summary["flight_hours"].sum()),
        "points": len(ph),
        "excluded": int(bad.sum()),
        "point_days": int(ph["day"].nunique()),
        "by_side": ph["side"].value_counts().to_dict(),
        "events": ev["type"].value_counts().to_dict(),
        "sites": rows,
        "lanes": lanes,
        "months": months,
        "monthly": monthly,
        "west_box": {"lat": LAT, "lon": LON, "min_ac_hours": MIN_AC_HOURS, "days_tested": int(tr["day"].nunique())},
        "trend": trend,
        "trust": trust,
        "lull_text": lull_text,
        "else_text": else_text,
        "view": VIEW,
        "coast": coastline(),
        "firs": fir_lines(),
        "places": {k: PLACES[k] for k in LABELLED},
    }
    txt = json.dumps(out, separators=(",", ":"), default=lambda x: x.item())
    assert "hexes" not in txt and '"reg"' not in txt
    OUT.write_text(txt, encoding="utf8")
    print(f"{OUT}: {len(txt) / 1024:.0f} KB, {len(rows)} sites, missing {out['missing']}")


if __name__ == "__main__":
    main()
