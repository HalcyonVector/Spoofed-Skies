"""Drift benchmark: spoofing injected into real flights from quiet days.

    python -m eval.drift_benchmark

Scenes are split by day: some to train on, some to set the alarm threshold, the rest to test.
Every method is compared at the same false alarm rate on real, untouched flights.

Kinds injected
    jump          moved at once to a small circuit at about 97 kt (as seen near Delhi)
    drift_plain   pulled away over 5 to 20 minutes, reported speed and heading still the real ones
    drift_matched the same, but speed and heading are faked to agree with the false track
Each with and without a shift in GPS altitude.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

import geo
from models import drift

TRACKS, SCENES = Path("data/kaggle/labelled_tracks.parquet"), Path("data/kaggle/scenes.csv")
OUT = Path("data/derived/drift_benchmark.json")
KINDS = ("jump", "drift_plain", "drift_matched")
PER_HOURS = 100  # one false alarm allowed per this many flight-hours
COLS = {
    "aircraft_id": "hex",
    "seconds_utc": "t",
    "alt_baro_ft": "alt_baro",
    "alt_gnss_ft": "alt_geom",
    "ground_speed_kt": "gs",
    "track_deg": "track",
}


def load(scene_ids) -> pd.DataFrame:
    d = pd.read_parquet(TRACKS, filters=[("scene_id", "in", list(map(int, scene_ids)))]).rename(columns=COLS)
    d["hex"] = d["scene_id"].astype(str) + "-" + d["hex"].astype(str)
    return d.sort_values(["hex", "t"], kind="stable").reset_index(drop=True)


def clean(d: pd.DataFrame) -> pd.DataFrame:
    """Drop aircraft that make an impossible move or fly too slowly for their height.

    A quiet day has no false position shared by three aircraft, but can still hold one or two
    spoofed aircraft. Left in, they would teach the model that spoofing is normal.
    """
    same = d["hex"].eq(d["hex"].shift())
    dt = d["t"].diff()
    km = geo.haversine_km(d["lat"].shift(), d["lon"].shift(), d["lat"], d["lon"])
    jump = same & (km >= 5) & (km / geo.KM_PER_NM / dt.clip(lower=0.1) * 3600 >= 1200)
    slow = (d["alt_baro"] > 12000) & (d["gs"] < 130)
    return d[~d["hex"].isin(d.loc[jump | slow, "hex"])].reset_index(drop=True)


def flight_hours(d: pd.DataFrame) -> float:
    gap = d["t"].diff()[d["hex"].eq(d["hex"].shift())]
    return float(gap[gap <= drift.MAX_GAP_S].sum() / 3600)


def inject(d: pd.DataFrame, share: float, seed: int) -> pd.DataFrame:
    """Spoof a share of the flight stretches that last at least 12 minutes."""
    rng = np.random.default_rng(seed)
    d = d.reset_index(drop=True)
    seg = (d["hex"].ne(d["hex"].shift()) | (d["t"].diff() > drift.MAX_GAP_S)).cumsum()
    a = {c: d[c].to_numpy(float).copy() for c in ("t", "lat", "lon", "alt_geom", "gs", "track")}
    y, kind, case = np.zeros(len(d), int), np.full(len(d), "", object), np.full(len(d), -1)
    gone = np.zeros(len(d), bool)
    n = 0
    for _, idx in d.groupby(seg).indices.items():
        t = a["t"][idx]
        if t[-1] - t[0] < 720 or rng.random() > share:
            continue
        k = KINDS[n % 3]
        start = t[0] + rng.uniform(150, min(t[-1] - t[0] - 480, 3600))
        i = idx[(t >= start) & (t < start + rng.uniform(480, 1500))]
        if len(i) < 20:
            continue
        el, coslat = a["t"][i] - a["t"][i[0]], np.cos(np.radians(a["lat"][i[0]]))
        brg, far = rng.uniform(0, 2 * np.pi), rng.uniform(5, 60)
        if k == "jump":
            far = rng.uniform(30, 200)
            r = rng.uniform(1.0, 1.6)
            ph = el * (97 * geo.KM_PER_NM / 3600) / r + rng.uniform(0, 6)
            a["lat"][i] = a["lat"][i[0]] + (far * np.cos(brg) + r * np.cos(ph)) / drift.KM
            a["lon"][i] = a["lon"][i[0]] + (far * np.sin(brg) + r * np.sin(ph)) / drift.KM / coslat
            a["gs"][i], a["track"][i] = 97 + rng.normal(0, 0.4, len(i)), (np.degrees(ph) + 90) % 360
        else:
            ramp = rng.uniform(300, 1200)
            q = np.clip(el / ramp, 0, 1)
            q = q * q * (3 - 2 * q)  # starts and ends gently
            a["lat"][i] += q * far * np.cos(brg) / drift.KM
            a["lon"][i] += q * far * np.sin(brg) / drift.KM / coslat
            if k == "drift_matched":
                dq = np.where(el < ramp, 6 * (el / ramp) * (1 - el / ramp) / ramp, 0) * far * 3600 / geo.KM_PER_NM  # kt
                tr = np.radians(a["track"][i])
                vx, vy = a["gs"][i] * np.sin(tr) + dq * np.sin(brg), a["gs"][i] * np.cos(tr) + dq * np.cos(brg)
                a["gs"][i], a["track"][i] = np.round(np.hypot(vx, vy), 1), np.degrees(np.arctan2(vx, vy)) % 360
        shifted = rng.random() < 0.5
        if shifted:
            a["alt_geom"][i] += np.clip(el / rng.uniform(1, 600), 0, 1) * rng.choice([-1, 1]) * rng.uniform(500, 4000)
        y[i], kind[i], case[i] = 1, k + ("_alt" if shifted else ""), n
        if rng.random() < 0.4:  # receivers often lose the aircraft as it is taken over
            gone[i[el < rng.uniform(70, 240)]] = True
        n += 1
    return d.assign(**a, label=y, kind=kind, case=case)[~gone].reset_index(drop=True)


def prepare(d: pd.DataFrame) -> pd.DataFrame:
    d = d.reset_index(drop=True)
    d["row"] = np.arange(len(d))
    f = drift.features(d)
    for c in ("label", "kind", "case"):
        if c in d:
            f[c] = d[c].to_numpy()[f["src"]]
    return f


def threshold(f: pd.DataFrame, score: np.ndarray, hours: float) -> float:
    """Lowest threshold that stays within the allowed false alarms on untouched flights."""
    lo, hi = np.quantile(score, 0.5), np.nextafter(score.max(), np.inf)
    for _ in range(40):
        mid = (lo + hi) / 2
        if drift.episodes(f, drift.persistent(f, score, mid)) > hours / PER_HOURS:
            lo = mid
        else:
            hi = mid
    return float(hi)


def split(scenes: pd.DataFrame, seed: int):
    q = scenes[scenes["kind"] == "quiet"]
    rng = np.random.default_rng(seed)
    tr, ca, te = [], [], []
    for _, g in q.groupby("region"):
        ids = rng.permutation(g["scene_id"])
        n = len(ids)
        tr += list(ids[: round(n * 0.4)])
        ca += list(ids[round(n * 0.4) : round(n * 0.7)])
        te += list(ids[round(n * 0.7) :])
    return tr, ca, te


def run(seed: int) -> list[dict]:
    tr, ca, te = split(pd.read_csv(SCENES), seed)
    dtr, dca, dte = clean(load(tr)), clean(load(ca)), clean(load(te))
    ftr, fca, f0 = prepare(inject(dtr, 0.5, seed)), prepare(dca), prepare(dte)
    ft = prepare(inject(dte, 0.5, seed + 100))
    hca, hte = flight_hours(dca), flight_hours(dte)
    cols = [c for c in drift.columns(ftr) if c != "row"]
    model = drift.train(ftr[cols], ftr["label"].to_numpy(), seed)
    med = ftr[cols].median()
    iso = IsolationForest(n_estimators=200, random_state=seed).fit(
        ftr.loc[ftr["label"] == 0, cols].fillna(med).sample(100_000, random_state=seed)
    )
    scorers = {
        "speed check": lambda f: np.nan_to_num(f["res_rate_300"].to_numpy()),
        "isolation forest": lambda f: -iso.score_samples(f[cols].fillna(med)),
        "trained model": lambda f: model.predict_proba(f[cols])[:, 1],
    }
    # the rules, on the same cases: an impossible jump, or too slow for the height
    x = inject(dte, 0.5, seed + 100)
    kept = clean(x)
    c = x[x["label"] == 1].groupby(["case", "kind"])["hex"].first().reset_index()
    c["flag"] = ~c["hex"].isin(kept["hex"])
    out = [
        {"seed": seed, "method": "rules", "false_alarms_per_100h": 0.0, "cases": len(c), "hours": round(hte)}
        | {k: round(float(v), 3) for k, v in c.groupby("kind")["flag"].mean().items()}
    ]
    for name, s in scorers.items():
        thr = threshold(fca, s(fca), hca)
        flag = drift.persistent(ft, s(ft), thr)
        c = (
            ft[ft["label"] == 1]
            .assign(flag=flag[ft["label"] == 1])
            .groupby(["case", "kind"])["flag"]
            .any()
            .reset_index()
        )
        fa = drift.episodes(f0, drift.persistent(f0, s(f0), thr)) / hte * 100
        row = {
            "seed": seed,
            "method": name,
            "false_alarms_per_100h": round(fa, 2),
            "cases": len(c),
            "hours": round(hte),
        }
        row |= {k: round(float(v), 3) for k, v in c.groupby("kind")["flag"].mean().items()}
        out.append(row)
    return out


def main() -> None:
    r = pd.DataFrame([x for s in range(5) for x in run(s)])
    m = r.groupby("method").mean(numeric_only=True).drop(columns="seed").round(3)
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(r.to_string())
        print(m.T)
    OUT.write_text(json.dumps(m.reset_index().to_dict("records"), indent=1))


if __name__ == "__main__":
    main()
