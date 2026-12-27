"""Run all detectors over a date range of the local Parquet store.

python -m detect.run 2025-11-05 [--end 2025-11-06] [--data data] [--out data/derived]
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import airspace  # noqa: E402
import geo  # noqa: E402
from detect import events, jamming, phantom, spoofing, store  # noqa: E402

log = logging.getLogger("detect")


def label_airspace(cells: pd.DataFrame, ph: pd.DataFrame, ev: pd.DataFrame) -> None:
    """Add the FIR and India side ('india', 'border', 'outside') in place.

    Jamming cells use the cell centre; phantoms their own position; events the
    phantom position when there is one, otherwise the event centre.
    """
    if len(cells):
        la = cells["cell_lat"].astype(float) + geo.CELL_DEG / 2
        lo = cells["cell_lon"].astype(float) + geo.CELL_DEG / 2
        cells["fir"] = airspace.fir_of(la, lo)
        cells["side"] = ""  # only worked out for flagged cells: the boundary distance is the slow part
        f = cells["flagged"].to_numpy()
        if f.any():
            cells.loc[f, "side"] = airspace.side(la[f], lo[f])
    else:
        cells["fir"], cells["side"] = pd.Series(dtype=object), pd.Series(dtype=object)
    for df, la, lo in (
        (ph, ph.get("lat"), ph.get("lon")),
        (
            ev,
            ev["phantom_lat"].fillna(ev["lat"]) if len(ev) else None,
            ev["phantom_lon"].fillna(ev["lon"]) if len(ev) else None,
        ),
    ):
        if len(df):
            df["fir"] = airspace.fir_of(la, lo)
            df["side"] = airspace.side(la, lo)
            df["boundary_km"] = np.round(airspace.india_boundary_km(la, lo), 1)
        else:
            df["fir"], df["side"], df["boundary_km"] = (
                pd.Series(dtype=object),
                pd.Series(dtype=object),
                pd.Series(dtype=float),
            )


def run(data: Path, start: dt.date, end: dt.date) -> dict[str, pd.DataFrame]:
    pts = store.load_points(data, start, end)
    log.info("%d points, %d aircraft", len(pts), pts["hex"].nunique())
    cells = jamming.cell_hours(pts)
    jam = jamming.events(cells)
    feats = spoofing.fix_features(pts)
    jp = spoofing.entries(pts, feats)
    ph = phantom.phantom_points(jp)
    ev = events.build(jam, jp, ph)
    label_airspace(cells, ph, ev)
    log.info(
        "%d jamming cell-hours flagged, %d entries (jumps + stationary runs), %d phantom points, %d events",
        int(cells["flagged"].sum()),
        len(jp),
        len(ph),
        len(ev),
    )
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
