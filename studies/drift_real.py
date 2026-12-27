"""Does the drift model find real spoofing the rules missed?

    python -m studies.drift_real

Trained only on injected cases in quiet days, then run on the 40 real spoofed scenes, where it
has seen neither the days nor any real false position. Quiet days are scored by a model and
threshold that did not use them, and give the false alarm rate to compare with.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from eval import drift_benchmark as b
from models import drift

OUT = Path("data/derived")


def fit(train_ids, cal_ids, seed=0):
    f = b.prepare(b.inject(b.clean(b.load(train_ids)), 0.5, seed))
    cols = [c for c in drift.columns(f) if c != "row"]
    m = drift.train(f[cols], f["label"].to_numpy(), seed)
    d = b.clean(b.load(cal_ids))
    c = b.prepare(d)
    return m, cols, b.threshold(c, m.predict_proba(c[cols])[:, 1], b.flight_hours(d))


def alarms(d: pd.DataFrame, m, cols, thr) -> pd.DataFrame:
    """One row per alarm, with whether the aircraft is already labelled within 10 minutes."""
    f = b.prepare(d)
    f["score"] = m.predict_proba(f[cols])[:, 1]
    flag = drift.persistent(f, f["score"].to_numpy(), thr)
    h = f[flag].copy()
    h["ep"] = (h["hex"].ne(h["hex"].shift()) | (h["t"].diff() > 600)).cumsum()
    a = (
        h.groupby("ep")
        .agg(
            hex=("hex", "first"),
            start=("t", "min"),
            end=("t", "max"),
            lat=("lat", "median"),
            lon=("lon", "median"),
            alt=("alt", "median"),
            gs=("gs", "median"),
            res_km=("res_km_300", "max"),
            alt_shift=("alt_shift_300", "max"),
            score=("score", "max"),
            n=("t", "size"),
        )
        .reset_index(drop=True)
    )
    lab = d[d["on_false_position"]].groupby("hex")["t"].agg(["min", "max"])
    a = a.join(lab, on="hex")
    a["known"] = (a["start"] <= a["max"] + 600) & (a["end"] >= a["min"] - 600)
    a["nic_min"] = [d.loc[(d["hex"] == r.hex) & d["t"].between(r.start, r.end), "nic"].min() for r in a.itertuples()]
    a["nic_med"] = [d.loc[(d["hex"] == r.hex) & d["t"].between(r.start, r.end), "nic"].median() for r in a.itertuples()]
    return a.drop(columns=["min", "max"])


def folds() -> pd.Series:
    """Quiet scenes dealt into four groups, each with every region."""
    sc = pd.read_csv(b.SCENES)
    q = sc[sc["kind"] == "quiet"]
    rng = np.random.default_rng(0)
    return pd.concat([pd.Series(np.arange(len(g)) % 4, rng.permutation(g["scene_id"])) for _, g in q.groupby("region")])


def main() -> None:
    sc = pd.read_csv(b.SCENES)
    fold = folds()
    out = []
    for k in range(4):  # quiet scenes, each scored without having been used
        te, ca = fold.index[fold == k], fold.index[fold == (k + 1) % 4]
        m, cols, thr = fit(fold.index[(fold != k) & (fold != (k + 1) % 4)], ca, k)
        for s in te:
            d = b.clean(b.load([s]))
            out.append(alarms(d, m, cols, thr).assign(scene_id=s, hours=b.flight_hours(d)))
    m, cols, thr = fit(fold.index[fold != 0], fold.index[fold == 0])
    rec = []
    for s in sc.loc[sc["kind"] == "spoofed", "scene_id"]:
        d = b.load([s])
        a = alarms(d, m, cols, thr)
        out.append(a.assign(scene_id=s, hours=b.flight_hours(d)))
        lab = d[d["on_false_position"]].groupby("hex")["t"].agg(lambda t: t.max() - t.min())
        lab = lab[lab >= 180]
        rec.append((s, len(lab), lab.index.isin(a.loc[a["known"], "hex"]).sum()))
    a = pd.concat(out, ignore_index=True).merge(sc[["scene_id", "date", "region", "kind"]], on="scene_id")
    a.to_parquet(OUT / "drift_alarms.parquet", index=False)
    r = pd.DataFrame(rec, columns=["scene_id", "aircraft", "found"]).merge(sc[["scene_id", "region"]])
    r.to_csv(OUT / "drift_recall.csv", index=False)
    h = pd.DataFrame([(s, b.flight_hours(b.load([s]))) for s in sc["scene_id"]], columns=["scene_id", "hours"]).merge(
        sc[["scene_id", "region", "kind"]]
    )
    h.to_csv(OUT / "drift_hours.csv", index=False)
    print("threshold", round(thr, 4))
    print(r.groupby("region")[["aircraft", "found"]].sum())
    t = h.groupby(["region", "kind"])["hours"].sum().to_frame()
    t["new"] = a[~a["known"]].groupby(["region", "kind"]).size()
    t["per_100h"] = t["new"] / t["hours"] * 100
    print(t)
    n = a[~a["known"]]
    with pd.option_context("display.width", 220, "display.max_columns", 30, "display.max_rows", 70):
        print(
            n.drop(columns=["known", "hours", "hex"])
            .round(2)
            .sort_values(["kind", "scene_id", "start"])
            .groupby("kind")
            .head(35)
            .to_string()
        )
        print(
            n.groupby("kind")[["res_km", "alt_shift", "alt", "gs", "nic_med"]].describe(percentiles=[0.5]).T.to_string()
        )


if __name__ == "__main__":
    main()
