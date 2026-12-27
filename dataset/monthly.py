"""Monthly update of the Kaggle dataset: extend the published version to the end of last month.

    python -m dataset.monthly                    # builds data/kaggle_next, publishes nothing
    python -m dataset.monthly --to 2026-12-31

Everything comes from tables the nightly run keeps on GitHub, so no positions are downloaded. Published rows and
ids stay as they are. data/kaggle must hold the published version (kaggle datasets download fetches it).

After looking at data/kaggle_next:
1. kaggle datasets version -p data/kaggle_next -m "Data to 31 December 2026"
2. On the Kaggle page, upload the new cover, and check the usability score. Kaggle does not store the column
   descriptions sent by its upload tool. If those of sites.csv are gone, type them in again from DATA_DICTIONARY.md.
3. Replace data/kaggle with data/kaggle_next, so the next month starts from what is published.
"""

from __future__ import annotations

import argparse
import datetime as dt
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

from dataset import build

OLD, NEW, WORK = Path("data/kaggle"), Path("data/kaggle_next"), Path("data/month")
FILES = [
    "false_positions.csv",
    "sites.csv",
    "entries.parquet",
    "events.csv",
    "daily_summary.csv",
    "border_trend_test.csv",
    "jamming_cells.parquet",
    "coverage.parquet",
    "scenes.csv",
    "labelled_tracks.parquet",
]


def last_month_end(today: dt.date) -> str:
    return (today.replace(day=1) - dt.timedelta(days=1)).isoformat()


def missing_days(have: set[str], done: str, to: str) -> list[str]:
    """Days after the published version, up to the last one wanted, that the nightly run has not added."""
    return [d for d in pd.date_range(done, to).strftime("%Y-%m-%d") if d > done and d not in have]


def read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p) if p.suffix == ".csv" else pd.read_parquet(p)


def changed(old: pd.DataFrame, new: pd.DataFrame, done: str | None = None) -> bool:
    """Whether any published row differs in the new version. With done, only rows up to that day are compared."""
    if done is not None:
        new = new[new["date"].astype(str) <= done]
    return not old.reset_index(drop=True).equals(new.reset_index(drop=True))


def fetch(tag: str, folder: Path, pattern: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["gh", "release", "download", tag, "--dir", str(folder), "--clobber", "--pattern", pattern], check=True
    )


def cover() -> None:
    """Draw the cover from the new files with whichever of Chrome or Edge is installed."""
    found = [
        p
        for p in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        )
        if Path(p).exists()
    ] + [p for p in map(shutil.which, ("google-chrome", "chromium")) if p]
    if not found:
        print("No Chrome or Edge found, so the cover was not redrawn.")
        return
    to = (NEW / "dataset-cover-image.png").resolve()
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8155", "--bind", "127.0.0.1"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            subprocess.run(
                [
                    found[0],
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    f"--user-data-dir={profile}",
                    "--force-device-scale-factor=2",
                    "--window-size=1120,560",
                    "--virtual-time-budget=9000",
                    f"--screenshot={to}",
                    f"http://127.0.0.1:8155/dataset/cover.html?dir=/{NEW.as_posix()}",
                ],
                timeout=60,
                stderr=subprocess.DEVNULL,
            )
    finally:
        server.terminate()
    print(f"Cover: {to}" if to.exists() else "The cover was not drawn.")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default=last_month_end(dt.datetime.now(dt.UTC).date()))
    a = ap.parse_args(argv)
    lost = [f for f in FILES if not (OLD / f).exists()]
    if lost:
        raise SystemExit(f"data/kaggle is missing {lost}. Download the published version into it first.")
    done = read(OLD / "daily_summary.csv")["date"].max()
    if a.to < done:
        raise SystemExit(f"The published version already reaches {done}")

    shutil.rmtree(WORK, ignore_errors=True)
    shutil.rmtree(NEW, ignore_errors=True)
    fetch("atlas-state", WORK, "*")
    gaps = missing_days(set(read(WORK / "summary.csv")["day"]), done, a.to)
    if gaps:
        raise SystemExit(f"Not in the atlas yet: {gaps}. Let the nightly run add them first.")
    months = [m for m in pd.period_range(done[:7], a.to[:7], freq="M").astype(str) if a.to > done]
    for m in months:
        fetch(f"data-{m}", WORK / "jam", "jam_cells_*.parquet")
    days = [p for p in sorted((WORK / "jam").glob("*.parquet")) if done < p.stem[-10:] <= a.to]
    want = [d for d in pd.date_range(done, a.to).strftime("%Y-%m-%d") if d > done]
    if [p.stem[-10:] for p in days] != want:
        raise SystemExit("Some days have no jamming cells in the data release")
    if days:
        jam = pd.concat([pd.read_parquet(p).assign(day=p.stem[-10:]) for p in days], ignore_index=True)
        jam.to_parquet(WORK / "all_jam_cells.parquet", index=False)

    build.main(
        ["--src", str(WORK), "--atlas", str(WORK / "data.json"), "--to", a.to, "--keep", str(OLD), "--out", str(NEW)]
    )

    print(f"\n{'file':26}{'published':>12}{'new':>12}")
    wrong = []
    for f in FILES:
        o, n = read(OLD / f), read(NEW / f)
        print(f"{f:26}{len(o):>12,}{len(n):>12,}")
        # sites.csv is a running total per place, so its rows are meant to change; its ids are not
        if f == "sites.csv":
            both = o.merge(n, on="site_id", how="left", suffixes=("", "_new"))
            bad = both["first_date_new"].isna().any() or (both["first_date"] != both["first_date_new"]).any()
        elif f == "jamming_cells.parquet":
            bad = changed(o, n.head(len(o)))
        elif f in ("border_trend_test.csv", "scenes.csv", "labelled_tracks.parquet"):
            bad = changed(o, n)
        elif f == "entries.parquet":
            bad = changed(o.sort_values(list(o.columns)), n.sort_values(list(n.columns)), done)
        else:
            bad = changed(o, n, done)
        if bad:
            wrong.append(f)
    if wrong:
        raise SystemExit(f"Published rows changed in {wrong}. Do not publish this.")
    cover()
    print(f"\nPublished rows are unchanged. {NEW} is ready, with data to {a.to}.")


if __name__ == "__main__":
    main()
