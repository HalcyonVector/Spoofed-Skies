"""Nightly update: add the days that are not in the atlas yet and rebuild its data file.

    python -m atlas.update plan  [--back 10]     # prints the missing days, oldest first
    python -m atlas.update add 2026-12-11        # after ingest: detect and append one day
    python -m atlas.update build                 # site/data.json

The combined tables live in data/derived. On GitHub they are kept in the `atlas-state` release
between runs, so the nightly job only ever needs the new day's positions.
Coverage is judged against the reference built over the whole archive, which is not refitted here.
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import pandas as pd

from detect import batch, coverage
from studies import border_trend

D, DATA = Path("data/derived"), Path("data")
STATE = [
    "all_events",
    "all_phantoms",
    "all_jumps",
    "coverage_cell_days",
    "coverage_reference",
    "border_density",
    "border_trend",
]


def plan(back: int, today: dt.date | None = None) -> list[str]:
    """Days up to yesterday that the atlas does not have. Looks back, so a missed run is caught up."""
    today = today or dt.datetime.now(dt.UTC).date()
    have = set(pd.read_csv(D / "summary.csv")["day"].astype(str))
    days = [(today - dt.timedelta(days=i)).isoformat() for i in range(back, 0, -1)]
    return [d for d in days if d not in have]


def append(name: str, new: pd.DataFrame, day: str) -> None:
    """Replace one day's rows in a combined table."""
    p = D / f"{name}.parquet"
    old = pd.read_parquet(p)
    old["day"] = old["day"].astype(str)
    old = old[old["day"] != day]
    if len(new):
        old = pd.concat([old, new.assign(day=day)[[c for c in old.columns]]], ignore_index=True)
    old.to_parquet(p, index=False)


def add(day: str) -> None:
    d = dt.date.fromisoformat(day)
    row = batch.one_day(DATA, D, d)
    for name in ("events", "phantoms", "jumps"):
        append(f"all_{name}", pd.read_parquet(D / f"{name}_{day}.parquet"), day)

    import duckdb

    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    cov = con.execute(
        f"select * from read_parquet('data/coverage/date={day}/coverage.parquet', hive_partitioning=0)"
    ).df()
    cov["hour"] = pd.to_datetime(cov["hour"], utc=True)
    cov = cov[cov["hour"].dt.strftime("%Y-%m-%d") == day]
    append("coverage_cell_days", coverage.cell_days(cov, pd.read_parquet(D / "coverage_reference.parquet")), day)
    dens = con.execute(f"""select '{day}' as day, count(*) as pts, count(distinct hex) as ac, count(distinct (hex, date_trunc('hour', ts))) as ac_hours
                           from 'data/points/date={day}/points.parquet' where {border_trend.WHERE}""").df()
    append("border_density", dens[dens["pts"] > 0], day)

    s = pd.read_csv(D / "summary.csv")  # last, so a day that failed half way is tried again
    s = pd.concat([s[s["day"].astype(str) != day], pd.DataFrame([row])], ignore_index=True).sort_values("day")
    s.to_csv(D / "summary.csv", index=False)
    print(day, row)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["plan", "add", "build", "state"])
    ap.add_argument("day", nargs="?")
    ap.add_argument("--back", type=int, default=10)
    a = ap.parse_args(argv)
    if a.what == "plan":
        print("\n".join(plan(a.back)))
    elif a.what == "add":
        add(a.day)
    elif a.what == "state":
        print(
            "\n".join(
                [f"{D.as_posix()}/{n}.parquet" for n in STATE]
                + [
                    f"{D.as_posix()}/summary.csv",
                    f"{D.as_posix()}/border_trend_summary.json",
                    f"{D.as_posix()}/false_confidence.json",
                    f"{D.as_posix()}/replay-latest.json",
                    "site/data.json",
                ]
            )
        )
    else:
        from atlas import build

        build.main()


if __name__ == "__main__":
    main()
