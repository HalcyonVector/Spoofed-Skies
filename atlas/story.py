"""Draw the figures of the written article (site/story.html) from the results.

    python -m atlas.story

The text lives in site/story.html; only what is between the figure markers is replaced.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

PAGE = Path("site/story.html")
K = Path("data/kaggle")


def circuits() -> str:
    """The false paths near Delhi on 2 November 2025, one dot per 60 m cell that was reported."""
    sc = pd.read_csv(K / "scenes.csv")
    sid = int(sc.loc[(sc["date"] == "2025-11-02") & (sc["region"] == "delhi"), "scene_id"].iloc[0])
    t = pd.read_parquet(
        K / "labelled_tracks.parquet", filters=[("scene_id", "==", sid)], columns=["lat", "lon", "false_position_id"]
    )
    t = t[t["false_position_id"] == t["false_position_id"].value_counts().index[0]]
    x = (t["lon"] - 77.59) * 111.2 * np.cos(np.radians(29.08))
    y = (29.115 - t["lat"]) * 111.2
    p = pd.DataFrame({"x": (x / 0.06).round().astype(int), "y": (y / 0.06).round().astype(int)}).drop_duplicates()
    p = p[p["x"].between(0, 180) & p["y"].between(0, 110)]
    d = "".join(f"M{a * 4} {b * 4}h0" for a, b in p.itertuples(index=False))
    km = 2 / 0.06 * 4
    return (
        f'<svg viewBox="-10 -6 740 452" role="img" aria-label="Two racetracks side by side and a rounded triangle, traced by the reported positions of 62 aircraft">'
        f'<path d="{d}" stroke="var(--hit)" stroke-width="5" stroke-linecap="round" fill="none"/>'
        f'<path d="M560 430h{km:.0f}" stroke="var(--ink2)" stroke-width="2"/><text x="{560 + km / 2:.0f}" y="420" text-anchor="middle">2 km</text></svg>'
    )


def rows(items, aria: str) -> str:
    """Labelled bars: (name, share, colour, note)."""
    out = []
    for i, (name, v, colour, note) in enumerate(items):
        y = i * 62
        out.append(
            f'<text class="strong head" x="0" y="{y + 16}">{name}</text><rect x="0" y="{y + 26}" width="{v * 600:.0f}" height="16" rx="3" fill="{colour}"/>'
            f'<text class="strong val" x="{v * 600 + 10:.0f}" y="{y + 40}">{v:.0%}{note}</text>'
        )
    return f'<svg viewBox="0 0 720 {len(items) * 62 - 10}" role="img" aria-label="{aria}">{"".join(out)}</svg>'


def main() -> None:
    d = json.loads(Path("site/data.json").read_text(encoding="utf8"))
    a, b = d["trend"]["rise"]["uniform"]["share"]
    t = d["trust"]
    m = {r["method"]: r for r in json.loads(Path("data/derived/drift_benchmark.json").read_text())}
    figs = {
        "circuits": circuits(),
        "trend": rows(
            [
                ("December 2023 to February 2024", a, "var(--before)", " of days"),
                ("March 2025 to December 2026", b, "var(--hit)", " of days"),
            ],
            "Share of well-covered days with a false position on the western border, at equal traffic",
        ),
        "trust": rows(
            [
                (n, t[k]["mostly_good"], "var(--hit)", "")
                for k, n in (
                    ("delhi", "Delhi and Meerut"),
                    ("west", "Western border"),
                    ("hyderabad", "Hyderabad"),
                    ("myanmar", "Myanmar"),
                )
            ],
            "Share of aircraft that mostly reported good GPS quality while shown at a false position",
        ),
        "model": rows(
            [
                ("First model (Isolation Forest)", m["isolation forest"]["drift_plain"], "var(--before)", ""),
                ("Fixed rules", m["rules"]["drift_plain"], "var(--before)", ""),
                ("New trained model", m["trained model"]["drift_plain"], "var(--hit)", ""),
            ],
            "Share of simulated slow drifts caught",
        ),
    }
    s = PAGE.read_text(encoding="utf8")
    for k, svg in figs.items():
        s, n = re.subn(rf"(<!--fig:{k}-->).*?(<!--/fig-->)", lambda q, svg=svg: q[1] + svg + q[2], s, flags=re.S)
        assert n == 1, k
    PAGE.write_text(s, encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
