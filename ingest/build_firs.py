"""Build reference/firs.geojson: the flight information regions in and around the study box.

    python -m ingest.build_firs [--source path/to/Boundaries.geojson]

Source: VATSpy Data Project Boundaries.geojson (CC BY-SA 4.0,
https://github.com/vatsimnetwork/vatspy-data-project). Only whole FIRs are kept
(ids without a sector suffix) and their polygons are copied unchanged.
These are community-maintained boundaries drawn from published AIPs, not the
official AIP coordinates, so treat edges as accurate to a few kilometres.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import requests

URL = "https://raw.githubusercontent.com/vatsimnetwork/vatspy-data-project/master/Boundaries.geojson"
OUT = Path(__file__).resolve().parents[1] / "reference" / "firs.geojson"

# FIR id -> (FIR name, state). India's four FIRs first: they win any overlap.
FIRS = {
    "VIDF": ("Delhi", "India"),
    "VABF": ("Mumbai", "India"),
    "VECF": ("Kolkata", "India"),
    "VOMF": ("Chennai", "India"),
    "OPLR": ("Lahore", "Pakistan"),
    "OPKR": ("Karachi", "Pakistan"),
    "OAKX": ("Kabul", "Afghanistan"),
    "VNSM": ("Kathmandu", "Nepal"),
    "VGFR": ("Dhaka", "Bangladesh"),
    "VYYF": ("Yangon", "Myanmar"),
    "VCCF": ("Colombo", "Sri Lanka"),
    "VRMF": ("Male", "Maldives"),
    "VTBB": ("Bangkok", "Thailand"),
    "ZPPP": ("Kunming", "China"),
    "ZULS": ("Lhasa", "China"),
    "ZWWW": ("Urumqi", "China"),
    "UTDD": ("Dushanbe", "Tajikistan"),
    "WMFC": ("Kuala Lumpur", "Malaysia"),
    "WIIF": ("Jakarta", "Indonesia"),
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path)
    a = ap.parse_args(argv)
    if a.source:
        src = json.loads(a.source.read_text(encoding="utf-8"))
    else:
        r = requests.get(URL, timeout=60)
        r.raise_for_status()
        src = r.json()
    feats = {f["properties"]["id"]: f for f in src["features"]}
    out = []
    for fid, (name, state) in FIRS.items():
        f = feats[fid]
        geom = f["geometry"]
        coords = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        coords = [[[[round(x, 4), round(y, 4)] for x, y in ring] for ring in poly] for poly in coords]
        out.append(
            {
                "type": "Feature",
                "properties": {"id": fid, "name": name, "state": state},
                "geometry": {"type": "MultiPolygon", "coordinates": coords},
            }
        )
    doc = {
        "type": "FeatureCollection",
        "attribution": "FIR boundaries from the VATSpy Data Project, CC BY-SA 4.0, "
        "https://github.com/vatsimnetwork/vatspy-data-project",
        "features": out,
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} with {len(out)} FIRs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
