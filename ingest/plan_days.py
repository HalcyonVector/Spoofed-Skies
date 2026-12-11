"""List the days in a range that are not yet stored as release assets.

    python -m ingest.plan_days 2025-11-01 2025-11-15 --done done.txt --max 20

`done.txt` holds asset names already uploaded (one per line, from `gh release
view --json assets`). Prints a JSON list of ISO dates for a workflow matrix.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path


def asset_name(day: dt.date, kind: str = "points") -> str:
    return f"{kind}-{day:%Y-%m-%d}.parquet"


def release_tag(day: dt.date) -> str:
    return f"data-{day:%Y-%m}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("start", type=dt.date.fromisoformat)
    ap.add_argument("end", type=dt.date.fromisoformat)
    ap.add_argument("--done", type=Path)
    ap.add_argument("--max", type=int, default=20)
    a = ap.parse_args(argv)
    done = set(a.done.read_text().split()) if a.done and a.done.exists() else set()
    todo, d = [], a.start
    while d <= a.end and len(todo) < a.max:
        if asset_name(d) not in done or asset_name(d, "coverage") not in done:
            todo.append(d.isoformat())
        d += dt.timedelta(days=1)
    print(json.dumps(todo))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
