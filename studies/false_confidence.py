"""How often does an aircraft report good GPS quality while its position is false?

    python -m studies.false_confidence

Uses every stored report at every false position, not only the entries. "Good" is NIC 7 or more,
the usual cut-off on interference maps. Then asks what such a map, drawn from the same reports,
would have shown around each false position while it was active.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import geo
from atlas.build import artefact, region_of
from dataset.build import label
from detect import spoofing

D = Path("data/derived")
GOOD = 7
NEAR_KM = 100.0


def day(args) -> pd.DataFrame:
    date, ph = args
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'; SET threads=1")
    hexes = sorted(set(",".join(ph["hexes"]).split(",")))
    src = ",".join(f"'{s}'" for s in spoofing.GNSS_SOURCES)
    p = con.execute(f"""select hex, ts, lat, lon, gs, nic, nacp, sil from 'data/points/date={date}/points.parquet'
                        where not ground and src in ({src}) and hex in ({",".join(f"'{h}'" for h in hexes)}) order by hex, ts""").df()
    p["t"] = (p["ts"] - pd.Timestamp(date, tz="UTC")).dt.total_seconds()
    p["id"] = label(p, ph)
    f = p[p["id"] >= 0].copy()
    f["dt"] = f.groupby(["hex", "id"])["t"].diff().clip(upper=60).fillna(0)
    f["good"] = (f["nic"] >= GOOD).where(f["nic"].notna())
    g = (
        f.dropna(subset="nic")
        .assign(good_s=lambda x: x["dt"] * x["good"].astype(float))
        .groupby(["id", "hex"])
        .agg(
            reports=("nic", "size"),
            good=("good", "mean"),
            first_t=("t", "min"),
            secs=("dt", "sum"),
            good_s=("good_s", "sum"),
            nacp=("nacp", "median"),
            sil=("sil", "median"),
        )
        .reset_index()
    )
    # again without the first 2 minutes, in case an old quality value was still being carried over
    f["since"] = f["t"] - f.groupby(["hex", "id"])["t"].transform("min")
    late = (
        f[f["since"] >= 120]
        .dropna(subset="nic")
        .groupby(["id", "hex"])["good"]
        .agg(lambda x: x.astype(float).mean())
        .rename("good_late")
        .reset_index()
    )
    g = g.merge(late, how="left", on=["id", "hex"])
    # the same aircraft in the 10 minutes before it was first moved
    prev = p[p["id"] < 0].merge(g[["id", "hex", "first_t"]].rename(columns={"id": "fid"}), on="hex")
    prev = prev[prev["t"].between(prev["first_t"] - 600, prev["first_t"] - 1)]
    g = g.merge(
        prev.groupby(["fid", "hex"])["nic"].median().rename("nic_before").reset_index().rename(columns={"fid": "id"}),
        how="left",
        on=["id", "hex"],
    )
    return g.assign(date=date)


def map_view(ph: pd.DataFrame) -> pd.DataFrame:
    """For each false position: the busiest view an hourly interference map had within NEAR_KM."""
    c = pd.read_parquet(
        D / "all_jam_cells.parquet",
        columns=["hour", "cell_lat", "cell_lon", "rated", "flagged"],
        filters=[("rated", "==", True)],
    )
    by = dict(tuple(c.groupby("hour")))
    rows = []
    for r in ph.itertuples():
        hrs = [by[h] for h in pd.date_range(r.start.floor("h"), r.end.floor("h"), freq="h") if h in by]
        x = pd.concat(hrs) if hrs else c.iloc[:0]
        x = (
            x[
                geo.haversine_km(x["cell_lat"].astype(float) + 0.25, x["cell_lon"].astype(float) + 0.25, r.lat, r.lon)
                <= NEAR_KM
            ]
            if len(x)
            else x
        )
        rows.append((r.false_position_id, len(x), bool(x["flagged"].any()) if len(x) else False))
    return pd.DataFrame(rows, columns=["id", "rated_cells", "map_flag"])


def main() -> None:
    raw = pd.read_parquet(D / "all_phantoms.parquet")
    ph = raw[~artefact(raw)].reset_index(drop=True)
    ph["day"], ph["region"] = ph["day"].astype(str), region_of(ph)
    ph["false_position_id"] = np.arange(1, len(ph) + 1)
    with ProcessPoolExecutor(5) as ex:
        a = pd.concat(ex.map(day, list(ph.groupby("day")), chunksize=4), ignore_index=True)
    a = a.merge(ph[["false_position_id", "region", "side"]].rename(columns={"false_position_id": "id"}), on="id")
    a = a.merge(map_view(ph), on="id")
    a.to_parquet(D / "false_confidence.parquet", index=False)

    rng = np.random.default_rng(0)
    a["always"], a["mostly"], a["never"] = a["good"] == 1, a["good"] >= 0.5, a["good"] == 0

    def summary(g: pd.DataFrame) -> pd.Series:
        ids = g["id"].unique()
        n, k = g.groupby("id").size().reindex(ids).to_numpy(), g.groupby("id")["mostly"].sum().reindex(ids).to_numpy()
        i = rng.integers(0, len(ids), (2000, len(ids)))  # resample whole false positions
        lo, hi = np.percentile(k[i].sum(1) / n[i].sum(1), [2.5, 97.5])
        was_good = g[g["nic_before"] >= GOOD]
        s = g.drop_duplicates("id")
        s = s[s["rated_cells"] > 0]
        return pd.Series(
            {
                "positions": len(ids),
                "aircraft": len(g),
                "mostly_good": g["mostly"].mean(),
                "lo": lo,
                "hi": hi,
                "always_good": g["always"].mean(),
                "never_good": g["never"].mean(),
                "mostly_good_after_2min": (g["good_late"].dropna() >= 0.5).mean(),
                "time_good": g["good_s"].sum() / g["secs"].sum(),
                "had_good_before": len(was_good),
                "kept_good": was_good["mostly"].mean(),
                "map_rated": len(s),
                "map_missed": 1 - s["map_flag"].mean(),
                "positions_all_good": (g.groupby("id")["mostly"].min()).mean(),
                "positions_any_good": g.groupby("id")["mostly"].max().mean(),
            }
        )

    t = pd.concat([a.groupby("region")[a.columns.tolist()].apply(summary), summary(a).to_frame("all").T])
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(t.round(3).T)
        a["year"] = a["date"].str[:4]
        print(a.pivot_table(index="year", columns="region", values="mostly", aggfunc=["mean", "size"]).round(3))
        print(a.loc[a["mostly"], ["nacp", "sil"]].value_counts(normalize=True).head(6))
    (D / "false_confidence.json").write_text(
        json.dumps(t.round(4).reset_index(names="region").to_dict("records"), indent=1)
    )


if __name__ == "__main__":
    main()
