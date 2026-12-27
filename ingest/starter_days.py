"""The starter day set: event windows plus a fortnightly random baseline.

    python -m ingest.starter_days > studies/starter_days.txt

Event windows
    1-15 Nov 2025         Delhi spoofing event and its run-up
    29 Apr - 19 May 2025  India-Pakistan tensions (6-12 May) and a week either side
    30 May - 5 Jun 2024   start of near-daily Jodhpur spoofing (Lo et al.)
    1 Oct 2025            Rajasthan border phantom point
Baseline
    one random day per 14-day block from 12 Nov 2023 (start of the study period;
    the archive itself goes back to 16 Feb 2023) to the last published day,
    seeded so the list is reproducible
"""

from __future__ import annotations

import datetime as dt
import random

FIRST_ARCHIVE_DAY = dt.date(2023, 11, 12)  # study start, kept so the seeded list does not change
SEED = 20231112


def _span(a: dt.date, b: dt.date) -> list[dt.date]:
    return [a + dt.timedelta(days=i) for i in range((b - a).days + 1)]


def starter_days(last: dt.date) -> list[dt.date]:
    days = set()
    days |= set(_span(dt.date(2025, 11, 1), dt.date(2025, 11, 15)))
    days |= set(_span(dt.date(2025, 4, 29), dt.date(2025, 5, 19)))
    days |= set(_span(dt.date(2024, 5, 30), dt.date(2024, 6, 5)))
    days.add(dt.date(2025, 10, 1))
    rng = random.Random(SEED)
    block = FIRST_ARCHIVE_DAY
    while block <= last:
        end = min(block + dt.timedelta(days=13), last)
        days.add(block + dt.timedelta(days=rng.randrange((end - block).days + 1)))
        block += dt.timedelta(days=14)
    return sorted(d for d in days if FIRST_ARCHIVE_DAY <= d <= last)


if __name__ == "__main__":
    for d in starter_days(dt.date.today() - dt.timedelta(days=1)):
        print(d.isoformat())
