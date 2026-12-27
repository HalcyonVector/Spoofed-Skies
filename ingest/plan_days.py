"""List the days in a range that are not yet stored as release assets.

    python -m ingest.plan_days 2025-11-01 2025-11-15 --done done.txt --max 20
    python -m ingest.plan_days --list studies/starter_days.txt --done done.txt --max 200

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
    ap.add_argument("start", type=dt.date.fromisoformat, nargs="?")
    ap.add_argument("end", type=dt.date.fromisoformat, nargs="?")
    ap.add_argument("--list", type=Path, help="file with one ISO date per line")
    ap.add_argument("--done", type=Path)
    ap.add_argument("--max", type=int, default=20)
    a = ap.parse_args(argv)
    done = set(a.done.read_text().split()) if a.done and a.done.exists() else set()
    if a.list:
        wanted = [dt.date.fromisoformat(x) for x in a.list.read_text().split()]
    elif a.start and a.end:
        wanted = [a.start + dt.timedelta(days=i) for i in range((a.end - a.start).days + 1)]
    else:
        ap.error("give start and end, or --list")
    todo = [d.isoformat() for d in wanted if asset_name(d) not in done or asset_name(d, "coverage") not in done][
        : a.max
    ]
    print(json.dumps(todo))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
