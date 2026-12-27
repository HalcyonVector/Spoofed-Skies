"""Score detectors on synthetic injections: rules vs Isolation Forest.

    python -m eval.benchmark

Fix-level precision/recall, plus injection-level recall split by NIC-high and
NIC-low (an injection counts as caught when any of its fixes is flagged).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from detect import spoofing  # noqa: E402
from eval import synthetic  # noqa: E402
from models import isoforest  # noqa: E402


def _report(name: str, f: pd.DataFrame, pred: np.ndarray) -> dict:
    y = f["label"].to_numpy().astype(bool)
    tp, fp, fn = int((pred & y).sum()), int((pred & ~y).sum()), int((~pred & y).sum())
    inj = f[f["inject"] != ""].assign(pred=pred[f["inject"].to_numpy() != ""])
    caught = inj.groupby("inject")["pred"].any()
    kinds = caught.index.str.split(":").str[1]
    return {
        "model": name,
        "precision": round(tp / max(1, tp + fp), 3),
        "recall_fix": round(tp / max(1, tp + fn), 3),
        "recall_nic_high": round(float(caught[kinds == "nic_high"].mean()), 3),
        "recall_nic_low": round(float(caught[kinds == "nic_low"].mean()), 3),
        "recall_drift": round(float(caught[kinds == "drift"].mean()), 3),
        "injections": int(len(caught)),
    }


def run(seeds=range(5)) -> pd.DataFrame:
    out = []
    for s in seeds:
        df = synthetic.inject(synthetic.clean_tracks(seed=s), seed=s + 100)
        f = spoofing.fix_features(df)
        f = f.merge(df[["hex", "ts", "label", "inject"]], on=["hex", "ts"], how="left")
        rules = spoofing.rule_segments(f)
        score = isoforest.fit_score(f, seed=s)
        # same alert budget as the rules, so the comparison is fair
        thr = np.quantile(score, 1 - max(0.005, rules.mean()))
        out.append(_report("rules", f, rules) | {"seed": s})
        out.append(_report("isolation_forest", f, score >= thr) | {"seed": s})
    return pd.DataFrame(out)


if __name__ == "__main__":
    r = run()
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print(
        r.groupby("model")[["precision", "recall_fix", "recall_nic_high", "recall_nic_low", "recall_drift"]]
        .mean()
        .round(3)
    )
