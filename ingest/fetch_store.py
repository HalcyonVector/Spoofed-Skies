"""Pull processed days from the project's own data releases into data/.

    python -m ingest.fetch_store 2025-11-01 2025-11-15 --repo OWNER/REPO
    python -m ingest.fetch_store --list studies/starter_days.txt --repo OWNER/REPO [--force]

Only the days asked for are downloaded, so the laptop holds a small slice.
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import requests

from ingest.plan_days import asset_name, release_tag

URL = "https://github.com/{repo}/releases/download/{tag}/{name}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("start", type=dt.date.fromisoformat, nargs="?")
    ap.add_argument("end", type=dt.date.fromisoformat, nargs="?")
    ap.add_argument("--list", type=Path, help="file with one ISO date per line")
    ap.add_argument("--force", action="store_true", help="download again even if the file exists")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", type=Path, default=Path("data"))
    a = ap.parse_args(argv)
    if a.list:
        days = [dt.date.fromisoformat(x) for x in a.list.read_text().split()]
    elif a.start and a.end:
        days = [a.start + dt.timedelta(days=i) for i in range((a.end - a.start).days + 1)]
    else:
        ap.error("give start and end, or --list")
    session = requests.Session()
    for d in days:
        for kind in ("points", "coverage"):
            dest = a.out / kind / f"date={d:%Y-%m-%d}" / f"{kind}.parquet"
            if dest.exists() and not a.force:
                continue
            r = session.get(URL.format(repo=a.repo, tag=release_tag(d), name=asset_name(d, kind)), timeout=120)
            if r.status_code == 404:
                print(f"missing {kind} {d}")
                continue
            r.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            print(f"got {dest} ({len(r.content) / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
