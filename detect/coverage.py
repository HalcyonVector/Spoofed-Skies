"""Coverage model: was a cell-hour actually observed?

Expected traffic for a cell at an hour of day is the long-run median of unique
aircraft seen there over the reference days. A cell-hour is "unknown" when we
saw too little of what normally flies there, so it is never reported as clean.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import airspace  # noqa: E402
import geo  # noqa: E402

MIN_AIRCRAFT = 5
MIN_RATIO = 0.3

# Cell-day model
MIN_DAYS_SEEN = 3  # a cell-hour needs this many reference days before it has an expectation
MIN_EXPECTED = 24.0  # expected aircraft-hours per cell-day below this: "sparse", never rated
OBSERVED_SHARE = 0.5  # share of expected traffic seen for a cell-day (or area-day) to count as observed
SITE_RADIUS_KM = 150.0  # area around a phantom site whose coverage decides if the site was observable


def expected_traffic(cov: pd.DataFrame) -> pd.DataFrame:
    c = cov.assign(hod=cov["hour"].dt.hour)
    return (
        c.groupby(["cell_lat", "cell_lon", "hod"], observed=True)["aircraft"].median().rename("expected").reset_index()
    )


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


# --- cell-day model -------------------------------------------------------
#
# Receivers come and go, so a day with no detection near a site means nothing
# unless aircraft there were actually being received. For every 0.5 degree cell
# and hour of day, "expected" is the median count of aircraft seen on reference
# days when the cell had any traffic at all. A cell-day's completeness is the
# share of that expected traffic that was seen (capped hour by hour, so a busy
# hour cannot make up for a missing one). Completeness is bimodal in practice:
# a cell is either fed by a receiver that day or it is not.


def reference(cov: pd.DataFrame) -> pd.DataFrame:
    c = cov.assign(hod=cov["hour"].dt.hour, day=cov["hour"].dt.date)
    ref = (
        c.groupby(["cell_lat", "cell_lon", "hod"], observed=True)
        .agg(expected=("aircraft", "median"), days_seen=("day", "nunique"))
        .reset_index()
    )
    return ref[ref["days_seen"] >= MIN_DAYS_SEEN].reset_index(drop=True)


def cell_days(cov: pd.DataFrame, ref: pd.DataFrame) -> pd.DataFrame:
    """One row per reference cell and day in `cov`: expected, seen, completeness, status, fir, side."""
    c = cov.assign(hod=cov["hour"].dt.hour, day=cov["hour"].dt.date)
    days = pd.DataFrame({"day": sorted(c["day"].unique())})
    grid = ref.merge(days, how="cross")
    m = grid.merge(
        c[["cell_lat", "cell_lon", "hod", "day", "aircraft"]], on=["cell_lat", "cell_lon", "hod", "day"], how="left"
    )
    m["seen"] = np.minimum(m["aircraft"].fillna(0), m["expected"])
    cd = (
        m.groupby(["day", "cell_lat", "cell_lon"], observed=True)
        .agg(expected=("expected", "sum"), seen=("seen", "sum"))
        .reset_index()
    )
    cd["completeness"] = cd["seen"] / cd["expected"]
    cd["status"] = np.where(
        cd["expected"] < MIN_EXPECTED, "sparse", np.where(cd["completeness"] >= OBSERVED_SHARE, "observed", "unknown")
    )
    lat_c = cd["cell_lat"].astype(float) + geo.CELL_DEG / 2
    lon_c = cd["cell_lon"].astype(float) + geo.CELL_DEG / 2
    cells = pd.DataFrame(
        {"cell_lat": cd["cell_lat"], "cell_lon": cd["cell_lon"], "lat_c": lat_c, "lon_c": lon_c}
    ).drop_duplicates(["cell_lat", "cell_lon"])
    cells["fir"] = airspace.fir_of(cells["lat_c"], cells["lon_c"])
    cells["india"] = np.isin(cells["fir"], airspace.INDIA)
    return cd.merge(cells, on=["cell_lat", "cell_lon"])


def area_days(cd: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    """Traffic-weighted completeness for groups of cells (e.g. by FIR) per day."""
    rated = cd[cd["status"] != "sparse"]
    g = (
        rated.groupby(["day"] + ([by] if isinstance(by, str) else by), observed=True)
        .agg(
            cells=("completeness", "size"),
            expected=("expected", "sum"),
            seen=("seen", "sum"),
            observed_cells=("status", lambda s: int((s == "observed").sum())),
        )
        .reset_index()
    )
    g["completeness"] = g["seen"] / g["expected"]
    g["observed"] = g["completeness"] >= OBSERVED_SHARE
    return g


def site_days(cd: pd.DataFrame, lat: float, lon: float, radius_km: float = SITE_RADIUS_KM) -> pd.DataFrame:
    """Per day: was the area within radius_km of a point observed?"""
    d = geo.haversine_km(lat, lon, cd["lat_c"].to_numpy(), cd["lon_c"].to_numpy())
    near = cd[(d <= radius_km) & (cd["status"] != "sparse")]
    g = near.groupby("day").agg(expected=("expected", "sum"), seen=("seen", "sum")).reset_index()
    g["completeness"] = g["seen"] / g["expected"]
    g["observed"] = g["completeness"] >= OBSERVED_SHARE
    return g


def cells_days(cd: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame:
    """Per day: was a given set of cells observed? `cells` has cell_lat, cell_lon.

    For a spoofing site this should be the cells its victims were really flying
    in (their position just before the jump), not the cells around the phantom
    point: a phantom over Myanmar can capture aircraft received hundreds of km away.
    """
    k = cells[["cell_lat", "cell_lon"]].astype("float32").drop_duplicates()
    near = cd.assign(cell_lat=cd["cell_lat"].astype("float32"), cell_lon=cd["cell_lon"].astype("float32")).merge(
        k, on=["cell_lat", "cell_lon"]
    )
    g = near.groupby("day").agg(expected=("expected", "sum"), seen=("seen", "sum")).reset_index()
    g["completeness"] = g["seen"] / g["expected"]
    g["observed"] = g["completeness"] >= OBSERVED_SHARE
    return g


def load_all(data: Path) -> pd.DataFrame:
    import duckdb

    glob = (data / "coverage" / "**" / "*.parquet").as_posix()
    con = duckdb.connect()
    try:
        con.execute("SET TimeZone='UTC'")
        df = con.execute(f"select * from read_parquet('{glob}', hive_partitioning=1, union_by_name=1)").df()
    finally:
        con.close()
    df["hour"] = pd.to_datetime(df["hour"], utc=True)
    # a day's file can carry a few hours of the neighbouring days: keep only its own UTC date
    keep = df["hour"].dt.strftime("%Y-%m-%d") == df["date"].astype(str)
    return df[keep].drop(columns=["date"]).reset_index(drop=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the cell-day coverage model for every stored day.")
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path, default=Path("data/derived"))
    a = ap.parse_args(argv)
    cov = load_all(a.data)
    ref = reference(cov)
    cd = cell_days(cov, ref)
    a.out.mkdir(parents=True, exist_ok=True)
    ref.to_parquet(a.out / "coverage_reference.parquet", index=False)
    cd.to_parquet(a.out / "coverage_cell_days.parquet", index=False)
    fir = area_days(cd, "fir")
    fir.to_parquet(a.out / "coverage_fir_days.parquet", index=False)
    print(f"{cd['day'].nunique()} days, {len(ref):,} reference cell-hours, {len(cd):,} cell-days")
    print(cd["status"].value_counts().to_string())
    t = fir.groupby("fir")["observed"].agg(["sum", "size"]).rename(columns={"sum": "observed_days", "size": "days"})
    print(t.sort_values("observed_days", ascending=False).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
