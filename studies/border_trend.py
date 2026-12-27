"""Is the rise in western border spoofing real, or just better receiver coverage?

Every well-covered day is cropped to the same box and run through the same detectors.
Each later day is then cut down to the traffic footprint of a randomly paired early day:
in every (hour, cell, altitude band) it keeps no more aircraft than that early day had,
and the fix rate per aircraft-hour is thinned to the early day's. If the rise were only
coverage, the thinned later days would look like the early ones.

The thinning costs detections by itself (victims bunched into a phantom's cell are the
first to be cut by the early day's cap, and dropped fixes break up slow runs), so early
days are thinned against each other too. The fair comparison is thinned early against
thinned later, never thinned later against early as recorded.

Two thinnings: "footprint" as above, and "uniform", which drops whole aircraft at random
to match the early day's aircraft-hours and then its fix rate.

The same test is run on the apparent lull of July to September 2026.

    python -m studies.border_trend
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import airspace  # noqa: E402
import geo  # noqa: E402
from detect import phantom, spoofing, store  # noqa: E402

DATA, OUT = Path("data"), Path("data/derived")
LAT, LON = (29.0, 33.5), (72.5, 76.5)
MIN_AC_HOURS = 300  # early median is about 420; leaves out partial days
EARLY_END = "2024-04-01"
REPS = 3
# July to September 2026 looks quiet, but its days also have the thinnest data.
QUIET, QUIET_AROUND = ("2026-07-01", "2026-10-01"), ("2026-04-01", "2027-01-01")
WHERE = f"lat BETWEEN {LAT[0]} AND {LAT[1]} AND lon BETWEEN {LON[0]} AND {LON[1]}"


def load(day: str) -> pd.DataFrame:
    d = dt.date.fromisoformat(day)
    p = store.load_points(DATA, d, d, WHERE)
    p["hour"] = p["ts"].dt.hour
    p["cla"], p["clo"] = geo.cell_of(p["lat"].to_numpy(), p["lon"].to_numpy())
    p["band"] = np.digitize(p["alt_baro"].astype(float).fillna(0), [10000, 25000])
    return p


def border_density() -> pd.DataFrame:
    """Aircraft-hours per day in the box, for every stored day."""
    import duckdb

    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    df = con.execute(f"""SELECT CAST(date AS VARCHAR) AS day, count(*) AS pts, count(DISTINCT hex) AS ac,
        count(DISTINCT (hex, date_trunc('hour', ts))) AS ac_hours
        FROM read_parquet('{DATA.as_posix()}/points/*/points.parquet', hive_partitioning=1, union_by_name=1)
        WHERE {WHERE} GROUP BY 1 ORDER BY 1""").df()
    df.to_parquet(OUT / "border_density.parquet", index=False)
    return df


STRATA = ["hour", "cla", "clo", "band"]


def footprint(p: pd.DataFrame) -> tuple[pd.Series, float]:
    return p.groupby(STRATA)["hex"].nunique(), len(p) / len(p[["hex", "hour"]].drop_duplicates())


def thin(p: pd.DataFrame, target: pd.Series, rate: float, rng) -> pd.DataFrame:
    hexes = p["hex"].unique()
    order = dict(zip(hexes, rng.permutation(len(hexes))))
    u = p[STRATA + ["hex"]].drop_duplicates()
    u["rank"] = u["hex"].map(order)
    u["rank"] = u.groupby(STRATA)["rank"].rank(method="first")
    u = u.join(target.rename("cap"), on=STRATA)
    u = u[u["rank"] <= u["cap"].fillna(0)]
    q = p.merge(u[STRATA + ["hex"]], on=STRATA + ["hex"])
    if q.empty:
        return q
    own = len(q) / len(q[["hex", "hour"]].drop_duplicates())
    if own > rate:
        q = q[rng.random(len(q)) < rate / own]
    return q.sort_values(["hex", "ts"], kind="stable").reset_index(drop=True)


def thin_uniform(p: pd.DataFrame, ac_hours: int, rate: float, rng) -> pd.DataFrame:
    per = p.groupby("hex")["hour"].nunique()
    per = per.iloc[rng.permutation(len(per))]
    q = p[p["hex"].isin(per.index[per.cumsum() <= ac_hours])]
    if q.empty:
        return q
    own = len(q) / len(q[["hex", "hour"]].drop_duplicates())
    if own > rate:
        q = q[rng.random(len(q)) < rate / own]
    return q.reset_index(drop=True)


def measure(p: pd.DataFrame) -> dict:
    r = {
        "ac": p["hex"].nunique(),
        "ac_hours": len(p[["hex", "hour"]].drop_duplicates()),
        "pts": len(p),
        "has_category": float(p["category"].notna().mean()) if len(p) else np.nan,
        "phantoms": 0,
        "border_phantoms": 0,
        "victims": 0,
        "entries": 0,
    }
    if p.empty:
        return r
    p = p.drop(columns=STRATA)
    e = spoofing.entries(p)
    r["entries"] = len(e)
    ph = phantom.phantom_points(e)
    if len(ph):
        b = ph[airspace.side(ph["lat"], ph["lon"]) == "border"]
        r["phantoms"], r["border_phantoms"] = len(ph), len(b)
        r["victims"] = len({h for s in b["hexes"] for h in str(s).split(",")})
    return r


def work(job) -> list[dict]:
    day, partners, seed = job
    p = load(day)
    out = [{"day": day, "variant": "as_recorded", "rep": 0, "partner": ""} | measure(p)]
    for k, e in enumerate(partners):
        ep = load(e)
        target, rate = footprint(ep)
        n = len(ep[["hex", "hour"]].drop_duplicates())
        q = thin(p, target, rate, np.random.default_rng(seed + k))
        out.append({"day": day, "variant": "footprint", "rep": k, "partner": e} | measure(q))
        q = thin_uniform(p, n, rate, np.random.default_rng(seed + k))
        out.append({"day": day, "variant": "uniform", "rep": k, "partner": e} | measure(q))
    return out


def compare(a: pd.DataFrame, b: pd.DataFrame, rng) -> dict:
    """Share of days with a border phantom in two groups, with a bootstrap interval over days."""

    def per_day(x):
        x = x.assign(hit=(x["border_phantoms"] > 0).astype(float))
        return x.groupby("day")[["hit", "victims", "ac_hours", "pts"]].mean()

    a, b = per_day(a), per_day(b)
    ha, hb = a["hit"].to_numpy(), b["hit"].to_numpy()
    d = [rng.choice(hb, len(hb)).mean() - rng.choice(ha, len(ha)).mean() for _ in range(4000)]
    lo, hi = np.percentile(d, [2.5, 97.5])
    return {
        "days": [len(a), len(b)],
        "share": [round(ha.mean(), 3), round(hb.mean(), 3)],
        "diff_ci": [round(lo, 3), round(hi, 3)],
        "victims": [round(a["victims"].mean(), 2), round(b["victims"].mean(), 2)],
        "ac_hours": [round(a["ac_hours"].median()), round(b["ac_hours"].median())],
    }


def main() -> None:
    dens = border_density()
    days = dens.loc[dens["ac_hours"] >= MIN_AC_HOURS, "day"].astype(str).tolist()
    early = [d for d in days if d < EARLY_END]
    quiet = [d for d in days if QUIET[0] <= d < QUIET[1]]
    around = [d for d in days if QUIET_AROUND[0] <= d < QUIET_AROUND[1]]
    rng = np.random.default_rng(7)

    def jobs(test, partners, salt):
        return [
            (d, list(rng.choice([e for e in partners if e != d], REPS, replace=False)), salt + 1000 * i)
            for i, d in enumerate(test)
        ]

    with ProcessPoolExecutor(4) as ex:
        trend = pd.DataFrame([x for r in ex.map(work, jobs(days, early, 0)) for x in r])
        lull = pd.DataFrame([x for r in ex.map(work, jobs(around, quiet, 10**7)) for x in r])
    trend.to_parquet(OUT / "border_trend.parquet", index=False)
    lull.to_parquet(OUT / "border_lull.parquet", index=False)

    res = {"rise": {}, "rise_same_season": {}, "lull": {}}
    cold = pd.to_datetime(trend["day"]).dt.month.isin([12, 1, 2, 3])
    for v in ("as_recorded", "uniform", "footprint"):
        t = trend[trend["variant"] == v]
        res["rise"][v] = compare(t[t["day"] < EARLY_END], t[t["day"] >= EARLY_END], rng)
        t = t[cold.loc[t.index]]
        res["rise_same_season"][v] = compare(t[t["day"] < EARLY_END], t[t["day"] >= EARLY_END], rng)
        # quiet days thinned against each other, versus the days around them thinned the same way
        x = lull[lull["variant"] == v]
        isq = x["day"].isin(quiet)
        res["lull"][v] = compare(x[~isq], x[isq], rng)
    (OUT / "border_trend_summary.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
