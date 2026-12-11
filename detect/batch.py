"""Run detection over a list of days and combine the results.

    python -m detect.batch --list studies/starter_days.txt [--workers 4]

Each day is run on its own (as the nightly job does) and written to
data/derived/<table>_<date>.parquet. The combined tables go to
data/derived/all_<table>.parquet with a `day` column, plus a per-day summary
in data/derived/summary.csv. Days missing from the local store are skipped
and listed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detect import coverage, run  # noqa: E402
from detect import store  # noqa: E402

log = logging.getLogger("batch")
TABLES = ("events", "phantoms", "jumps", "jam_cells")


def one_day(data: Path, out: Path, day: dt.date) -> dict:
    t0 = time.time()
    res = run.run(data, day, day)
    for name, df in res.items():
        df.to_parquet(out / f"{name}_{day:%Y-%m-%d}.parquet", index=False)
    pts = store.load_points(data, day, day)
    ev = res["events"]
    return {
        "day": day.isoformat(),
        "points": len(pts),
        "aircraft": int(pts["hex"].nunique()),
        "category_share": float(pts["category"].notna().mean()) if "category" in pts else 0.0,
        "flight_hours": round(coverage.flight_hours(pts), 1),
        "jam_cell_hours": int(res["jam_cells"]["flagged"].sum()),
        "entries": len(res["jumps"]),
        "phantoms": len(res["phantoms"]),
        "events": len(ev),
        "spoofing_events": int(ev["type"].isin(["spoofing", "mixed"]).sum()),
        "jamming_events": int((ev["type"] == "jamming").sum()),
        "seconds": round(time.time() - t0, 1),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", type=Path, required=True)
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path, default=Path("data/derived"))
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    a.out.mkdir(parents=True, exist_ok=True)

    days = [dt.date.fromisoformat(x) for x in a.list.read_text().split()]
    have = [d for d in days if (a.data / "points" / f"date={d:%Y-%m-%d}" / "points.parquet").exists()]
    missing = sorted(set(days) - set(have))
    if missing:
        log.warning("%d days not in the local store: %s", len(missing), ", ".join(map(str, missing)))

    rows, failed = [], []
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        futs = {pool.submit(one_day, a.data, a.out, d): d for d in have}
        for k, f in enumerate(as_completed(futs), 1):
            d = futs[f]
            try:
                rows.append(f.result())
                log.info("[%d/%d] %s done", k, len(have), d)
            except Exception as e:  # keep going; report at the end
                failed.append((d, repr(e)))
                log.error("[%d/%d] %s failed: %r", k, len(have), d, e)

    summary = pd.DataFrame(rows).sort_values("day")
    summary.to_csv(a.out / "summary.csv", index=False)
    for name in TABLES:
        parts = []
        for d in have:
            p = a.out / f"{name}_{d:%Y-%m-%d}.parquet"
            if p.exists():
                df = pd.read_parquet(p)
                if len(df):
                    parts.append(df.assign(day=d.isoformat()))
        if parts:
            pd.concat(parts, ignore_index=True).to_parquet(a.out / f"all_{name}.parquet", index=False)
    print(f"days run: {len(rows)}, failed: {len(failed)}, missing locally: {len(missing)}")
    for d, e in failed:
        print(f"  FAILED {d}: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
