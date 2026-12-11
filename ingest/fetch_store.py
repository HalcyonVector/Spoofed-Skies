"""Pull processed days from the project's own data releases into data/.

    python -m ingest.fetch_store 2025-11-01 2025-11-15 --repo OWNER/REPO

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
    ap.add_argument("start", type=dt.date.fromisoformat)
    ap.add_argument("end", type=dt.date.fromisoformat)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", type=Path, default=Path("data"))
    a = ap.parse_args(argv)
    d = a.start
    while d <= a.end:
        for kind in ("points", "coverage"):
            dest = a.out / kind / f"date={d:%Y-%m-%d}" / f"{kind}.parquet"
            if dest.exists():
                continue
            r = requests.get(URL.format(repo=a.repo, tag=release_tag(d), name=asset_name(d, kind)), timeout=120)
            if r.status_code == 404:
                print(f"missing {kind} {d}")
                continue
            r.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            print(f"got {dest} ({len(r.content) / 1e6:.1f} MB)")
        d += dt.timedelta(days=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
