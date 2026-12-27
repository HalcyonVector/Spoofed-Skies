"""Turn one day of adsb.lol globe history into a small India Parquet store.

    python -m ingest.process_day 2025-11-05 --out data
    python -m ingest.process_day 2025-11-05 --tar local.tar   # for tests / local files

Writes
    <out>/points/date=YYYY-MM-DD/points.parquet     every fix inside the India box + margin
    <out>/coverage/date=YYYY-MM-DD/coverage.parquet unique aircraft and fixes per 0.5 deg cell per hour

Nothing is extracted to disk: the tar is read as a stream and each trace is
decoded in memory by a pool of worker processes.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import io
import logging
import os
import sys
import tarfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import orjson
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import geo  # noqa: E402

log = logging.getLogger("process_day")

LAT0, LAT1 = geo.LAT_MIN - geo.MARGIN_DEG, geo.LAT_MAX + geo.MARGIN_DEG
LON0, LON1 = geo.LON_MIN - geo.MARGIN_DEG, geo.LON_MAX + geo.MARGIN_DEG

COLUMNS = [
    "ts",
    "hex",
    "reg",
    "actype",
    "lat",
    "lon",
    "alt_baro",
    "alt_geom",
    "ground",
    "gs",
    "track",
    "vrate",
    "nic",
    "nacp",
    "sil",
    "src",
    "flags",
    "category",
]
SCHEMA = pa.schema(
    [
        ("ts", pa.timestamp("ms", tz="UTC")),
        ("hex", pa.string()),
        ("reg", pa.string()),
        ("actype", pa.string()),
        ("lat", pa.float64()),
        ("lon", pa.float64()),
        ("alt_baro", pa.int32()),
        ("alt_geom", pa.int32()),
        ("ground", pa.bool_()),
        ("gs", pa.float32()),
        ("track", pa.float32()),
        ("vrate", pa.int32()),
        ("nic", pa.int8()),
        ("nacp", pa.int8()),
        ("sil", pa.int8()),
        ("src", pa.string()),
        ("flags", pa.int16()),
        # ADS-B emitter category: A1 light, A2 small, A3 large, A4 B757-class, A5 heavy,
        # A6 high performance, A7 rotorcraft, B1-B7 gliders/UAV/etc. Added Dec 2026;
        # files written before then lack the column.
        ("category", pa.string()),
    ]
)
BATCH_BYTES = 64 << 20  # bytes of compressed traces handed to a worker at once


def _num(v):
    return v if isinstance(v, (int, float)) else None


def parse_trace(raw: bytes) -> list[tuple]:
    """Decode one trace_full file and return the rows inside the margin box.

    Integrity fields (nic, nac_p, sil) only appear in the periodic aircraft dict,
    so they are carried forward over every row, including rows outside the box.
    """
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    d = orjson.loads(raw)
    trace = d.get("trace") or []
    if not trace:
        return []
    base = float(d.get("timestamp") or 0.0)
    hexid = d.get("icao")
    reg, actype = d.get("r"), d.get("t")
    nic = nacp = sil = category = None
    out = []
    for r in trace:
        ac = r[8] if len(r) > 8 else None
        if ac:
            nic = ac.get("nic", nic)
            nacp = ac.get("nac_p", nacp)
            sil = ac.get("sil", sil)
            category = ac.get("category", category)
        lat, lon = r[1], r[2]
        if lat is None or lon is None or not (LAT0 <= lat <= LAT1 and LON0 <= lon <= LON1):
            continue
        alt = r[3]
        ground = alt == "ground"
        out.append(
            (
                base + r[0],
                hexid,
                reg,
                actype,
                lat,
                lon,
                None if ground else _num(alt),
                _num(r[10]) if len(r) > 10 else None,
                ground,
                _num(r[4]),
                _num(r[5]),
                _num(r[7]),
                nic,
                nacp,
                sil,
                r[9] if len(r) > 9 else None,
                r[6] if isinstance(r[6], int) else 0,
                category,
            )
        )
    return out


def parse_batch(raws: list[bytes]) -> tuple[list[tuple], int]:
    rows, bad = [], 0
    for raw in raws:
        try:
            rows.extend(parse_trace(raw))
        except Exception:  # a single corrupt file must not kill the day
            bad += 1
    return rows, bad


def iter_trace_batches(fileobj):
    """Yield lists of raw trace_full payloads from a streamed tar."""
    tar = tarfile.open(fileobj=fileobj, mode="r|")
    batch, size = [], 0
    for m in tar:
        if not m.isfile() or "/traces/" not in f"/{m.name.lstrip('./')}" or "trace_full_" not in m.name:
            continue
        f = tar.extractfile(m)
        if f is None:
            continue
        raw = f.read()
        batch.append(raw)
        size += len(raw)
        if size >= BATCH_BYTES:
            yield batch
            batch, size = [], 0
    if batch:
        yield batch


def rows_to_frame(rows: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame.from_records(rows, columns=COLUMNS)
    df["ts"] = pd.to_datetime((df["ts"] * 1000).round().astype("int64"), unit="ms", utc=True)
    for c, t in [
        ("alt_baro", "Int32"),
        ("alt_geom", "Int32"),
        ("vrate", "Int32"),
        ("nic", "Int8"),
        ("nacp", "Int8"),
        ("sil", "Int8"),
    ]:
        df[c] = pd.to_numeric(df[c], errors="coerce").round().astype(t)
    for c in ("gs", "track"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("float32")
    df["flags"] = df["flags"].astype("int16")
    df["ground"] = df["ground"].astype(bool)
    return df.sort_values(["hex", "ts"], kind="stable").reset_index(drop=True)


def coverage_table(df: pd.DataFrame) -> pd.DataFrame:
    """Unique aircraft and fixes per 0.5 deg cell per hour, inside the study box only."""
    inside = df[geo.in_box(df["lat"], df["lon"])]
    if inside.empty:
        return pd.DataFrame(columns=["hour", "cell_lat", "cell_lon", "aircraft", "points", "points_nic"])
    clat, clon = geo.cell_of(inside["lat"].to_numpy(), inside["lon"].to_numpy())
    t = pd.DataFrame(
        {
            "hour": inside["ts"].dt.floor("h"),
            "cell_lat": clat.astype("float32"),
            "cell_lon": clon.astype("float32"),
            "hex": inside["hex"],
            "has_nic": inside["nic"].notna(),
        }
    )
    g = t.groupby(["hour", "cell_lat", "cell_lon"], observed=True)
    return g.agg(aircraft=("hex", "nunique"), points=("hex", "size"), points_nic=("has_nic", "sum")).reset_index()


def write_parquet(df: pd.DataFrame, path: Path, schema: pa.Schema | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(df, schema=schema, preserve_index=False)
    pq.write_table(table, path, compression="zstd", compression_level=9)


def process(fileobj, day: dt.date, out: Path, workers: int) -> dict:
    t0 = time.time()
    rows, bad, n_batches = [], 0, 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = []
        for batch in iter_trace_batches(fileobj):
            pending.append(pool.submit(parse_batch, batch))
            n_batches += 1
            # keep memory bounded: never more than 2 batches per worker in flight
            while len(pending) >= 2 * workers:
                r, b = pending.pop(0).result()
                rows.extend(r)
                bad += b
        for fut in pending:
            r, b = fut.result()
            rows.extend(r)
            bad += b

    df = rows_to_frame(rows)
    # Keep only rows of this UTC day (traces can spill a few seconds either side)
    day_start = pd.Timestamp(day, tz="UTC")
    df = df[(df["ts"] >= day_start) & (df["ts"] < day_start + pd.Timedelta(days=1))]
    pts_path = out / "points" / f"date={day:%Y-%m-%d}" / "points.parquet"
    cov_path = out / "coverage" / f"date={day:%Y-%m-%d}" / "coverage.parquet"
    write_parquet(df, pts_path, SCHEMA)
    write_parquet(coverage_table(df), cov_path)
    stats = {
        "date": f"{day:%Y-%m-%d}",
        "points": int(len(df)),
        "aircraft": int(df["hex"].nunique()),
        "bad_traces": bad,
        "batches": n_batches,
        "nic_present_share": float(df["nic"].notna().mean()) if len(df) else 0.0,
        "points_mb": round(pts_path.stat().st_size / 1e6, 2),
        "seconds": round(time.time() - t0, 1),
    }
    log.info("%s", stats)
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("date", type=dt.date.fromisoformat)
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--tar", type=Path, help="read a local tar instead of streaming from GitHub")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.tar:
        with open(args.tar, "rb") as f:
            stats = process(f, args.date, args.out, args.workers)
    else:
        from ingest.download import DayStream

        stream = DayStream(args.date)
        stats = process(io.BufferedReader(stream, buffer_size=8 << 20), args.date, args.out, args.workers)
        stats["downloaded_gb"] = round(stream.bytes_read / 1e9, 2)
        stats["parts"] = stream.parts_seen
    print(orjson.dumps(stats).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
