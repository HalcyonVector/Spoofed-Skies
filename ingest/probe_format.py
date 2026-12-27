"""Check the archive format of a day without downloading it.

Fetches a 20 MB slice from the middle of the first part, resyncs to the next
tar header and runs the real parser over the traces in the slice (with the
India box widened to the whole world so every row is exercised).

    python -m ingest.probe_format 2023-11-15 2024-06-01 2025-11-05 2026-12-01
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import tarfile

import requests

from ingest import process_day as pdy
from ingest.download import candidate_layouts

OFFSET, SIZE = 1_000_000_000, 20 * 1024 * 1024


def probe(day: dt.date) -> dict:
    for url in (layout[0] for layout in candidate_layouts(day)):
        r = requests.get(url, headers={"Range": f"bytes={OFFSET}-{OFFSET + SIZE - 1}"}, timeout=120)
        if r.status_code != 404:
            break
    else:
        return {"date": str(day), "status": "no release"}
    r.raise_for_status()
    b = r.content
    off = next((i for i in range(0, len(b) - 512, 512) if b[i + 257 : i + 262] == b"ustar"), None)
    if off is None:
        return {"date": str(day), "status": "no tar header in slice"}
    raws = []
    old = pdy.BATCH_BYTES, (pdy.LAT0, pdy.LAT1, pdy.LON0, pdy.LON1)
    pdy.BATCH_BYTES = 1
    try:
        for batch in pdy.iter_trace_batches(io.BytesIO(b[off:])):
            raws += batch
    except tarfile.ReadError:
        pass  # the slice ends mid-member
    pdy.LAT0, pdy.LAT1, pdy.LON0, pdy.LON1 = -90, 90, -180, 180
    try:
        rows, bad = pdy.parse_batch(raws)
    finally:
        pdy.BATCH_BYTES, (pdy.LAT0, pdy.LAT1, pdy.LON0, pdy.LON1) = old
    df = pdy.rows_to_frame(rows) if rows else None
    return {
        "date": str(day),
        "status": "ok" if rows and not bad else "check",
        "traces": len(raws),
        "rows": len(rows),
        "bad": bad,
        "nic_share": round(float(df["nic"].notna().mean()), 4) if df is not None else None,
        "sources": sorted(df["src"].dropna().unique().tolist()) if df is not None else [],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dates", nargs="+", type=dt.date.fromisoformat)
    a = ap.parse_args(argv)
    ok = True
    for d in a.dates:
        res = probe(d)
        print(res)
        ok &= res["status"] == "ok"
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
