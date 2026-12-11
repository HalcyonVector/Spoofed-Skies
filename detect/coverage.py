"""Coverage model: was a cell-hour actually observed?

Expected traffic for a cell at an hour of day is the long-run median of unique
aircraft seen there over the reference days. A cell-hour is "unknown" when we
saw too little of what normally flies there, so it is never reported as clean.
"""
from __future__ import annotations

import pandas as pd

MIN_AIRCRAFT = 5
MIN_RATIO = 0.3


def expected_traffic(cov: pd.DataFrame) -> pd.DataFrame:
    c = cov.assign(hod=cov["hour"].dt.hour)
    return (c.groupby(["cell_lat", "cell_lon", "hod"], observed=True)["aircraft"]
             .median().rename("expected").reset_index())


def label(cov: pd.DataFrame, reference: pd.DataFrame | None = None) -> pd.DataFrame:
    exp = expected_traffic(reference if reference is not None else cov)
    c = cov.assign(hod=cov["hour"].dt.hour).merge(exp, on=["cell_lat", "cell_lon", "hod"], how="left")
    c["ratio"] = c["aircraft"] / c["expected"].clip(lower=1)
    c["status"] = "observed"
    c.loc[(c["aircraft"] < MIN_AIRCRAFT) | (c["ratio"] < MIN_RATIO), "status"] = "unknown"
    return c.drop(columns="hod")


def flight_hours(points: pd.DataFrame) -> float:
    """Observed airborne flight-hours: the denominator for every rate."""
    p = points[~points["ground"]].sort_values(["hex", "ts"])
    gap = p["ts"].diff().dt.total_seconds()
    same = p["hex"].eq(p["hex"].shift())
    # count gaps up to 5 minutes as observed time; longer gaps are unobserved
    return float(gap[same & (gap <= 300)].sum() / 3600.0)
