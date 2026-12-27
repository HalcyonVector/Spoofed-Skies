import datetime as dt
import gzip
import io
import tarfile

import orjson
import pandas as pd

from ingest import process_day as pdy

DAY = dt.date(2025, 11, 5)
BASE = 1762300800.0  # 2025-11-05 00:00 UTC


def _trace(icao, rows, reg="VT-TST", actype="A20N"):
    return {"icao": icao, "r": reg, "t": actype, "timestamp": BASE, "trace": rows}


def _row(dt_s, lat, lon, alt=30000, ac=None, src="adsb_icao", gs=420.0, flags=0):
    return [
        dt_s,
        lat,
        lon,
        alt,
        gs,
        90.0,
        flags,
        0,
        ac,
        src,
        (alt + 150) if isinstance(alt, int) else None,
        None,
        None,
        None,
    ]


def _tar(traces: dict[str, dict], gz=True) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name in ["./README.txt", "./heatmap/1.bin.ttf"]:
            data = b"x" * 10
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
        d = tarfile.TarInfo("./traces/")
        d.type = tarfile.DIRTYPE
        t.addfile(d)
        for icao, tr in traces.items():
            data = orjson.dumps(tr)
            if gz:
                data = gzip.compress(data)
            ti = tarfile.TarInfo(f"./traces/{icao[-2:]}/trace_full_{icao}.json")
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def test_carry_forward_filter_and_ground(tmp_path):
    ac = {"type": "adsb_icao", "nic": 8, "nac_p": 9, "sil": 3, "category": "A3"}
    traces = {
        # integrity dict appears while still outside the box and must carry into it
        "800abc": _trace(
            "800abc",
            [
                _row(0, 45.0, 60.0, ac=ac),  # outside box + margin: dropped
                _row(10, 28.5, 77.1),  # Delhi: kept, nic 8
                _row(20, 28.6, 77.2, ac={"nic": 0}),  # nic drops
                _row(30, 28.56, 77.10, alt="ground"),  # ground
            ],
        ),
        "a0c9c7": _trace("a0c9c7", [_row(5, 32.9, -97.0, ac=ac)]),  # Texas: dropped
        "~286ec7": _trace("~286ec7", []),
    }
    p = tmp_path / "day.tar"
    p.write_bytes(_tar(traces))
    with open(p, "rb") as f:
        stats = pdy.process(f, DAY, tmp_path / "out", workers=1)
    assert stats["points"] == 3 and stats["aircraft"] == 1 and stats["bad_traces"] == 0
    df = pd.read_parquet(tmp_path / "out/points/date=2025-11-05/points.parquet")
    assert list(df["nic"]) == [8, 0, 0]
    assert list(df["nacp"]) == [9, 9, 9]
    assert list(df["category"]) == ["A3", "A3", "A3"]  # carried forward like NIC
    assert df["ground"].tolist() == [False, False, True]
    assert pd.isna(df["alt_baro"].iloc[2])
    assert df["ts"].iloc[0] == pd.Timestamp("2025-11-05 00:00:10", tz="UTC")
    assert df["reg"].iloc[0] == "VT-TST" and df["src"].iloc[0] == "adsb_icao"
    cov = pd.read_parquet(tmp_path / "out/coverage/date=2025-11-05/coverage.parquet")
    assert cov["points"].sum() == 3 and cov["aircraft"].max() == 1


def test_margin_keeps_jump_just_outside_box():
    rows = pdy.parse_trace(
        orjson.dumps(_trace("800abd", [_row(0, 28.5, 77.1), _row(5, 38.5, 77.1), _row(9, 41.0, 77.1)]))
    )
    lats = [r[4] for r in rows]
    assert lats == [28.5, 38.5]  # 38.5 is inside the 3 degree margin, 41.0 is not


def test_plain_json_and_corrupt_trace(tmp_path):
    traces = {"800abe": _trace("800abe", [_row(1, 20.0, 80.0, ac={"nic": 7})])}
    raw = _tar(traces, gz=False)
    p = tmp_path / "d.tar"
    p.write_bytes(raw)
    with open(p, "rb") as f:
        assert pdy.process(f, DAY, tmp_path / "o", workers=1)["points"] == 1
    rows, bad = pdy.parse_batch([b"\x1f\x8bnot-gzip", orjson.dumps(traces["800abe"])])
    assert bad == 1 and len(rows) == 1
