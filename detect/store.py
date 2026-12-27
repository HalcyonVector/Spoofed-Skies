"""Read the Parquet store with DuckDB, pulling only the days asked for."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import pandas as pd


def days(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def _files(root: Path, kind: str, start: dt.date, end: dt.date) -> list[str]:
    files = []
    for d in days(start, end):
        p = root / kind / f"date={d:%Y-%m-%d}" / f"{kind}.parquet"
        if p.exists():
            files.append(p.as_posix())
    return files


def load(root: Path, kind: str, start: dt.date, end: dt.date, where: str = "", columns: str = "*") -> pd.DataFrame:
    files = _files(Path(root), kind, start, end)
    if not files:
        raise FileNotFoundError(f"no {kind} files in {root} for {start}..{end}")
    # union_by_name: files written before a column existed (e.g. category) read it as NULL
    sql = f"SELECT {columns} FROM read_parquet({files!r}, hive_partitioning=1, union_by_name=1)"
    if where:
        sql += f" WHERE {where}"
    con = duckdb.connect()
    try:
        return con.execute(sql).df()
    finally:
        con.close()


def load_points(root: Path, start: dt.date, end: dt.date, where: str = "") -> pd.DataFrame:
    df = load(root, "points", start, end, where)
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df.sort_values(["hex", "ts"], kind="stable").reset_index(drop=True)


def load_coverage(root: Path, start: dt.date, end: dt.date) -> pd.DataFrame:
    df = load(root, "coverage", start, end)
    df["hour"] = pd.to_datetime(df["hour"], utc=True)
    return df
