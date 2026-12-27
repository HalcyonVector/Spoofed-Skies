"""Run the trained drift model over stored days.

    python -m models.scan --train            # fit on the quiet days and save the model
    python -m models.scan [--days D1 D2 ...] # score every stored day, or only these

Writes one row per alarm to data/derived/model_alarms.parquet.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import joblib
import pandas as pd

from detect import spoofing
from models import drift

MODEL = Path("models/drift.joblib")
OUT = Path("data/derived/model_alarms.parquet")
COLS = ["hex", "day", "start", "end", "lat", "lon", "alt", "gs", "res_km", "alt_shift", "score", "n"]
_m = None


def train() -> None:
    from studies.drift_real import fit, folds

    fold = folds()
    m, cols, thr = fit(fold.index[fold != 0], fold.index[fold == 0])
    joblib.dump({"model": m, "cols": cols, "thr": thr}, MODEL, compress=3)
    print("threshold", round(thr, 4), MODEL.stat().st_size // 1024, "KB")


def alarms(p: pd.DataFrame, day: str, bundle: dict) -> pd.DataFrame:
    """p: hex, t, lat, lon, alt_baro, alt_geom, gs, track for one day."""
    if p.empty:
        return pd.DataFrame(columns=COLS)
    f = drift.features(p)
    if f.empty:
        return pd.DataFrame(columns=COLS)
    f["score"] = bundle["model"].predict_proba(f[bundle["cols"]])[:, 1]
    h = f[drift.persistent(f, f["score"].to_numpy(), bundle["thr"])].copy()
    h["ep"] = (h["hex"].ne(h["hex"].shift()) | (h["t"].diff() > 600)).cumsum()
    a = h.groupby("ep").agg(
        hex=("hex", "first"),
        start=("t", "min"),
        end=("t", "max"),
        lat=("lat", "median"),
        lon=("lon", "median"),
        alt=("alt", "median"),
        gs=("gs", "median"),
        res_km=("res_km_300", "max"),
        alt_shift=("alt_shift_300", "max"),
        score=("score", "max"),
        n=("t", "size"),
    )
    return a.reset_index(drop=True).assign(day=day)[COLS]


def day(d: str) -> pd.DataFrame:
    global _m
    _m = _m or joblib.load(MODEL)
    src = ",".join(f"'{s}'" for s in spoofing.GNSS_SOURCES)
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'; SET threads=1")
    p = con.execute(f"""select hex, epoch(ts) - epoch(timestamptz '{d} 00:00:00+00') t, lat, lon, alt_baro, alt_geom, gs, track
                        from 'data/points/date={d}/points.parquet' where not ground and src in ({src})""").df()
    con.close()
    return alarms(p, d, _m)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", action="store_true")
    ap.add_argument("--days", nargs="*")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    if a.train:
        return train()
    days = a.days or sorted(p.parent.name[5:] for p in Path("data/points").glob("date=*/points.parquet"))
    out = []
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(day, days), 1):
            out.append(r)
            if i % 50 == 0:
                print(i, "of", len(days), flush=True)
    r = pd.concat([x for x in out if len(x)], ignore_index=True)
    if a.days and OUT.exists():
        old = pd.read_parquet(OUT)
        r = pd.concat([old[~old["day"].isin(days)], r], ignore_index=True)
    r.sort_values(["day", "hex", "start"]).to_parquet(OUT, index=False)
    print(len(r), "alarms")


if __name__ == "__main__":
    main()
