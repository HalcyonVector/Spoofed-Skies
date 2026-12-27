"""Which flight information region (FIR) a position lies in.

Boundaries come from reference/firs.geojson (see reference/NOTICE.md). India's
four FIRs (Delhi, Mumbai, Kolkata, Chennai) are checked first, so where the
community-drawn polygons overlap a neighbour the position counts as Indian.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

PATH = Path(__file__).resolve().parent / "reference" / "firs.geojson"
INDIA = ("VIDF", "VABF", "VECF", "VOMF")


@lru_cache(maxsize=1)
def firs() -> list[dict]:
    doc = json.loads(PATH.read_text(encoding="utf-8"))
    out = []
    for f in doc["features"]:
        rings = [np.asarray(ring, dtype=float) for poly in f["geometry"]["coordinates"] for ring in poly]
        allpts = np.vstack(rings)
        out.append(
            {
                **f["properties"],
                "rings": rings,
                "bbox": (allpts[:, 0].min(), allpts[:, 0].max(), allpts[:, 1].min(), allpts[:, 1].max()),
            }
        )
    return out


def _inside(rings, lon, lat):
    """Even-odd rule over all rings, so holes and multi-part polygons both work."""
    inside = np.zeros(lon.shape, dtype=bool)
    for ring in rings:
        x1, y1 = ring[:-1, 0], ring[:-1, 1]
        x2, y2 = ring[1:, 0], ring[1:, 1]
        for a, b, c, d in zip(x1, y1, x2, y2):
            cross = (b > lat) != (d > lat)
            if not cross.any():
                continue
            xint = a + (lat - b) * (c - a) / (d - b if d != b else 1e-12)
            inside ^= cross & (lon < xint)
    return inside


def fir_of(lat, lon) -> np.ndarray:
    """FIR id for each position, or "" when it is in none of the loaded FIRs."""
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    out = np.full(lat.shape, "", dtype=object)
    todo = ~(np.isnan(lat) | np.isnan(lon))
    for f in firs():
        x0, x1, y0, y1 = f["bbox"]
        cand = todo & (lon >= x0) & (lon <= x1) & (lat >= y0) & (lat <= y1)
        if not cand.any():
            continue
        idx = np.flatnonzero(cand)
        hit = _inside(f["rings"], lon[idx], lat[idx])
        out[idx[hit]] = f["id"]
        todo[idx[hit]] = False
    return out


def state_of(fir_ids) -> np.ndarray:
    names = {f["id"]: f["state"] for f in firs()}
    return np.array([names.get(f, "") for f in np.atleast_1d(fir_ids)], dtype=object)


def in_india(lat, lon) -> np.ndarray:
    return np.isin(fir_of(lat, lon), INDIA)


@lru_cache(maxsize=1)
def _india_edges() -> np.ndarray:
    """Edges of the Indian FIRs that are not shared with another Indian FIR (the outer boundary)."""
    segs = []
    for f in firs():
        if f["id"] in INDIA:
            for ring in f["rings"]:
                segs.append(np.hstack([ring[:-1], ring[1:]]))
    s = np.vstack(segs)
    # drop internal edges: a segment whose midpoint lies inside another Indian FIR is not on the outer boundary
    mid_lon, mid_lat = (s[:, 0] + s[:, 2]) / 2, (s[:, 1] + s[:, 3]) / 2
    nudge = 0.01
    dx, dy = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
    norm = np.hypot(dx, dy).clip(1e-9)
    left = in_india(mid_lat + nudge * dx / norm, mid_lon - nudge * dy / norm)
    right = in_india(mid_lat - nudge * dx / norm, mid_lon + nudge * dy / norm)
    return s[left != right]


def india_boundary_km(lat, lon) -> np.ndarray:
    """Distance in km from each position to the outer edge of India's FIRs (local flat-earth approximation)."""
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    e = _india_edges()
    out = np.empty(lat.shape)
    for i, (la, lo) in enumerate(zip(lat, lon)):
        k = np.cos(np.radians(la)) * 111.32
        ax, ay = (e[:, 0] - lo) * k, (e[:, 1] - la) * 110.57
        bx, by = (e[:, 2] - lo) * k, (e[:, 3] - la) * 110.57
        dx, dy = bx - ax, by - ay
        t = np.clip(-(ax * dx + ay * dy) / (dx * dx + dy * dy).clip(1e-12), 0, 1)
        out[i] = np.sqrt((ax + t * dx) ** 2 + (ay + t * dy) ** 2).min()
    return out


BORDER_KM = 10.0  # boundary data is good to a few km; closer than this is "on the border"


def side(lat, lon) -> np.ndarray:
    """'india', 'border' (within BORDER_KM of the edge of India's FIRs) or 'outside'."""
    ind = in_india(lat, lon)
    near = india_boundary_km(lat, lon) <= BORDER_KM
    return np.where(near, "border", np.where(ind, "india", "outside"))
