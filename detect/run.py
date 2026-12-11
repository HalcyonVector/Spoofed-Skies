"""Run all detectors over a date range of the local Parquet store.

    python -m detect.run 2025-11-05 [--end 2025-11-06] [--data data] [--out data/derived]
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detect import events, jamming, phantom, spoofing, store  # noqa: E402

log = logging.getLogger("detect")


def run(data: Path, start: dt.date, end: dt.date) -> dict[str, pd.DataFrame]:
    pts = store.load_points(data, start, end)
    log.info("%d points, %d aircraft", len(pts), pts["hex"].nunique())
    cells = jamming.cell_hours(pts)
    jam = jamming.events(cells)
    feats = spoofing.fix_features(pts)
    jp = spoofing.entries(pts, feats)
    ph = phantom.phantom_points(jp)
    ev = events.build(jam, jp, ph)
    log.info("%d jamming cell-hours flagged, %d entries (jumps + stationary runs), %d phantom points, %d events",
             int(cells["flagged"].sum()), len(jp), len(ph), len(ev))
    return {"jam_cells": cells, "jumps": jp, "phantoms": ph, "events": ev}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("start", type=dt.date.fromisoformat)
    ap.add_argument("--end", type=dt.date.fromisoformat)
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path, default=Path("data/derived"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    end = args.end or args.start
    res = run(args.data, args.start, end)
    tag = f"{args.start:%Y-%m-%d}" if end == args.start else f"{args.start:%Y-%m-%d}_{end:%Y-%m-%d}"
    args.out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df.to_parquet(args.out / f"{name}_{tag}.parquet", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(res["phantoms"].drop(columns=["hexes", "jump_ids"]).to_string(index=False))
        print(res["events"].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
