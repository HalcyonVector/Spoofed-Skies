"""Build the public dataset (for Kaggle) from the detection results.

    python -m dataset.build [--out data/kaggle]

Aircraft addresses and registrations never leave this script: every aircraft gets a random
number that changes each day. Needs the full store in data/ and the tables in data/derived/
(see "Rebuild the Atlas" in the README).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import geo
from atlas.build import artefact, describe, drop_events, region_of
from detect import spoofing
from dataset.docs import write_docs
from studies.summarise_starter import _assign, sites, with_coverage

D = Path("data/derived")
SEED = 20251102
TRACK_KM = 300.0      # labelled tracks: aircraft within this distance of the day's main false position
NEAR_KM = 8.0         # on a false position: this near its centre...
SLOW_KT = 130.0       # ...and flying slower than this
EDGE_S = 120          # or within this many seconds of such a fix, when the speed is still the real one
STATUS = {"0": "no_data", "1": "unknown", "2": "covered_none_found", "3": "false_position"}


def pseudonyms(hexes: pd.Series, days: pd.Series, rng: np.random.Generator) -> pd.Series:
    """A random number per aircraft per day. The same aircraft gets unrelated numbers on other days."""
    out = pd.Series(0, index=hexes.index, dtype="int32")
    for _, i in days.groupby(days).groups.items():
        codes, uniq = pd.factorize(hexes.loc[i])
        out.loc[i] = (rng.permutation(len(uniq))[codes] + 1).astype("int32")
    return out


def label(p: pd.DataFrame, ph: pd.DataFrame) -> np.ndarray:
    """False position id per fix (-1 = none) from the day's clusters. p is sorted by hex, t."""
    out = np.full(len(p), -1)
    ts = p["ts"]
    for r in ph.itertuples():
        near = ((geo.haversine_km(p["lat"], p["lon"], r.lat, r.lon) < NEAR_KM) & p["hex"].isin(r.hexes.split(","))
                & ts.between(r.start - pd.Timedelta("30min"), r.end + pd.Timedelta("30min")))
        slow = near & (p.groupby("hex")["gs"].ffill() < SLOW_KT)
        t_slow = p["t"].where(slow).groupby(p["hex"])
        hit = slow | (near & ((p["t"] - t_slow.ffill() < EDGE_S) | (t_slow.bfill() - p["t"] < EDGE_S)))
        out[hit.to_numpy() & (out < 0)] = r.false_position_id
    return out


def choose_days(ph: pd.DataFrame, lanes: dict) -> pd.DataFrame:
    """Days for the labelled tracks: the biggest false positions, at most a few per place and month, plus quiet days."""
    rows = []
    india = ph[ph["region"].isin(["west", "delhi", "hyderabad"])].sort_values("aircraft", ascending=False)
    for region, want, per_site in (("west", 24, 4), ("delhi", 8, 8), ("hyderabad", 8, 8)):
        g = india[india["region"] == region].drop_duplicates("day")
        g = g[g.groupby(["site", g["day"].str[:7]]).cumcount() < 2] if region == "west" else g
        g = g[g.groupby("site").cumcount() < per_site].head(want)
        rows += [(r.day, region, "spoofed", r.lat, r.lon) for r in g.itertuples()]
    start = pd.Timestamp(lanes["start"])
    rng = np.random.default_rng(SEED)
    busy = {(r[0]) for r in rows}
    for region, n, centre in (("west", 10, (32.0, 74.8)), ("delhi", 5, (29.1, 77.6)), ("hyderabad", 5, (17.4, 78.5))):
        quiet = [(start + pd.Timedelta(days=i)).strftime("%Y-%m-%d") for i, c in enumerate(lanes["lanes"][region]) if c == "2"]
        # nothing found anywhere inside the scene, not only in the region
        close = set(ph.loc[geo.haversine_km(ph["lat"], ph["lon"], *centre) < TRACK_KM + 50, "day"])
        quiet = [d for d in quiet if d not in busy and d not in close]
        rows += [(d, region, "quiet", *centre) for d in sorted(rng.choice(quiet, n, replace=False))]
    return pd.DataFrame(rows, columns=["date", "region", "kind", "lat", "lon"])


def labelled_tracks(con, days: pd.DataFrame, ph: pd.DataFrame, rng) -> pd.DataFrame:
    parts = []
    src = ",".join(f"'{s}'" for s in spoofing.GNSS_SOURCES)
    for k, r in enumerate(days.itertuples(), 1):
        dl, do = TRACK_KM / 111.2, TRACK_KM / (111.2 * np.cos(np.radians(r.lat)))
        p = con.execute(
            f"""select hex, ts, lat, lon, alt_baro, alt_geom, gs, track, vrate, nic, nacp, sil, category
                from 'data/points/date={r.date}/points.parquet'
                where not ground and src in ({src}) and lat between {r.lat - dl} and {r.lat + dl}
                  and lon between {r.lon - do} and {r.lon + do} order by hex, ts""").df()
        p = p[geo.haversine_km(p["lat"], p["lon"], r.lat, r.lon) <= TRACK_KM].reset_index(drop=True)
        p["t"] = (p["ts"] - pd.Timestamp(r.date, tz="UTC")).dt.total_seconds()
        p["false_position_id"] = label(p, ph[ph["day"] == r.date])
        p["scene_id"], p["date"] = k, r.date
        parts.append(p)
    t = pd.concat(parts, ignore_index=True)
    t["aircraft_id"] = pseudonyms(t["hex"], t["scene_id"], rng)
    t["on_false_position"] = t["false_position_id"].ge(0)
    t["false_position_id"] = t["false_position_id"].where(t["on_false_position"]).astype("Int32")
    t = t.rename(columns={"t": "seconds_utc", "alt_baro": "alt_baro_ft", "alt_geom": "alt_gnss_ft", "gs": "ground_speed_kt",
                          "track": "track_deg", "vrate": "vertical_rate_fpm"})
    t["seconds_utc"] = t["seconds_utc"].round(1)
    t[["lat", "lon"]] = t[["lat", "lon"]].round(5)
    return t[["scene_id", "date", "aircraft_id", "seconds_utc", "lat", "lon", "alt_baro_ft", "alt_gnss_ft", "ground_speed_kt", "track_deg",
              "vertical_rate_fpm", "nic", "nacp", "sil", "category", "on_false_position", "false_position_id"]
             ].sort_values(["scene_id", "aircraft_id", "seconds_utc"], kind="stable").reset_index(drop=True)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/kaggle"))
    ap.add_argument("--owner", default="YOUR-KAGGLE-USERNAME")
    a = ap.parse_args(argv)
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng()          # not seeded: the numbers cannot be regenerated
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    atlas = json.loads(Path("site/data.json").read_text(encoding="utf8"))

    # false positions and the places they recur at (same ids as the atlas)
    raw = pd.read_parquet(D / "all_phantoms.parquet")
    bad = raw[artefact(raw)]
    ph = _assign(raw[~artefact(raw)])
    ph["day"] = ph["day"].astype(str)
    ph["region"] = region_of(ph)
    ph["false_position_id"] = np.arange(1, len(ph) + 1)
    fp = ph.assign(site_id=ph["site"], date=ph["day"], start_utc=ph["start"].dt.floor("s"), end_utc=ph["end"].dt.floor("s"),
                   entries=ph["jumps"], held_share=ph["frozen_share"].round(3), nic_ok_share=ph["nic_high_share"].round(3),
                   origin_spread_km=ph["origin_spread_km"].round(1), lat=ph["lat"].round(4), lon=ph["lon"].round(4),
                   alt_min_ft=ph["alt_min"], alt_max_ft=ph["alt_max"], boundary_km=ph["boundary_km"].round(1))[
        ["false_position_id", "site_id", "date", "start_utc", "end_utc", "lat", "lon", "region", "fir", "side", "boundary_km", "aircraft",
         "entries", "held_share", "nic_ok_share", "alt_min_ft", "alt_max_ft", "origin_spread_km"]]
    fp.to_csv(out / "false_positions.csv", index=False)

    jp = pd.read_parquet(D / "all_jumps.parquet")
    jp["day"] = jp["day"].astype(str)
    cd = pd.read_parquet(D / "coverage_cell_days.parquet")
    cd["day"] = cd["day"].astype(str)
    g = with_coverage(sites(ph.drop(columns="site")), ph, cd, jp).sort_index()
    st = pd.DataFrame({
        "site_id": g.index, "name": [describe(a, b) for a, b in zip(g["lat"], g["lon"])], "lat": g["lat"].round(4), "lon": g["lon"].round(4),
        "fir": g["fir"], "side": g["side"], "boundary_km": g["boundary_km"], "days_active": g["days"], "first_date": g["first"],
        "last_date": g["last"], "aircraft_total": g["victims"], "observed_days": g["observed_days"], "active_observed_days": g["hits_observed"],
        "rate": (g["hits_observed"] / g["observed_days"]).where(g["observed_days"] >= 100).round(3)})
    st.to_csv(out / "sites.csv", index=False)

    # one row per aircraft entry at a false position
    key = ph[["day", "jump_ids", "false_position_id"]].assign(jump_id=ph["jump_ids"].str.split(",")).explode("jump_id")
    key["jump_id"] = key["jump_id"].astype(int)
    en = key[["day", "jump_id", "false_position_id"]].merge(jp, on=["day", "jump_id"], validate="many_to_one")
    en["aircraft_id"] = pseudonyms(en["hex"], en["day"], rng)
    en = en.rename(columns={"day": "date", "kind": "sign", "alt_baro": "alt_baro_ft", "gs": "ground_speed_kt", "nic_after": "nic_during",
                            "dwell_s": "held_s", "dist_km": "jump_km", "implied_kt": "jump_kt"})
    en["time_utc"] = en["ts"].dt.floor("s")
    en["sign"] = en["sign"].replace({"stationary": "held"})
    en = en[["false_position_id", "date", "aircraft_id", "time_utc", "sign", "from_lat", "from_lon", "lat", "lon", "alt_baro_ft",
             "ground_speed_kt", "jump_km", "jump_kt", "nic_before", "nic_during", "held_s"]].round(
        {"from_lat": 5, "from_lon": 5, "lat": 5, "lon": 5, "jump_km": 1, "jump_kt": 0, "held_s": 1, "ground_speed_kt": 1})
    en.sort_values(["false_position_id", "time_utc"]).to_parquet(out / "entries.parquet", index=False, compression="zstd")

    ev = pd.read_parquet(D / "all_events.parquet")
    ev = drop_events(ev, bad)
    ev = ev.rename(columns={"start": "start_utc", "end": "end_utc", "day": "date", "phantom_lat": "false_lat", "phantom_lon": "false_lon",
                            "airport": "nearest_airport"})
    ev["start_utc"], ev["end_utc"] = ev["start_utc"].dt.floor("s"), ev["end_utc"].dt.floor("s")
    ev[["event_id", "date", "start_utc", "end_utc", "type", "lat", "lon", "false_lat", "false_lon", "nearest_airport", "aircraft_count",
        "min_nic", "score", "fir", "side", "boundary_km"]].round({"lat": 4, "lon": 4, "false_lat": 4, "false_lon": 4, "score": 4}
                                                                  ).to_csv(out / "events.csv", index=False)

    jam = pd.read_parquet(D / "all_jam_cells.parquet", filters=[("rated", "==", True)])
    jam = jam.rename(columns={"hour": "hour_utc", "degraded": "aircraft_degraded", "share": "degraded_share"})
    jam["degraded_share"] = jam["degraded_share"].round(4).astype("float32")
    for c in ("cell_lat", "cell_lon"):
        jam[c] = jam[c].astype("float32")
    for c in ("aircraft", "aircraft_degraded"):
        jam[c] = jam[c].astype("int16")
    jam[["hour_utc", "cell_lat", "cell_lon", "aircraft", "aircraft_degraded", "degraded_share", "flagged"]].to_parquet(
        out / "jamming_cells.parquet", index=False, compression="zstd")

    cov = cd.rename(columns={"day": "date", "expected": "expected_aircraft_hours", "seen": "seen_aircraft_hours"})
    cov["completeness"] = cov["completeness"].round(4).astype("float32")
    cov[["date", "cell_lat", "cell_lon", "expected_aircraft_hours", "seen_aircraft_hours", "completeness", "status", "fir"]].to_parquet(
        out / "coverage.parquet", index=False, compression="zstd")

    s = pd.read_csv(D / "summary.csv")
    daily = pd.DataFrame({"date": [d.strftime("%Y-%m-%d") for d in pd.date_range(atlas["start"], atlas["end"])]})
    daily = daily.merge(s.rename(columns={"day": "date", "points": "position_reports"})[["date", "position_reports", "aircraft", "flight_hours"]], how="left")
    daily["false_positions"] = daily["date"].map(fp["date"].value_counts()).fillna(0).astype(int)
    for t in ("jamming", "spoofing", "mixed"):
        daily[f"{t}_events"] = daily["date"].map(ev.loc[ev["type"] == t, "date"].astype(str).value_counts()).fillna(0).astype(int)
    for r in ("west", "delhi", "hyderabad", "myanmar"):
        daily[f"{r}_status"] = [STATUS[c] for c in atlas["lanes"][r]]
    daily["position_reports"] = daily["position_reports"].astype("Int64")
    daily["aircraft"] = daily["aircraft"].astype("Int64")
    daily.to_csv(out / "daily_summary.csv", index=False)

    tr = pd.read_parquet(D / "border_trend.parquet")
    tr["period"] = np.where(tr["day"] < "2024-04-01", "early", "later")
    tr["has_false_position"] = tr["border_phantoms"] > 0
    tr.rename(columns={"day": "date", "rep": "repeat", "partner": "matched_to_date", "ac": "aircraft", "ac_hours": "aircraft_hours",
                       "pts": "position_reports", "border_phantoms": "false_positions", "victims": "aircraft_moved"})[
        ["date", "period", "variant", "repeat", "matched_to_date", "aircraft", "aircraft_hours", "position_reports", "false_positions",
         "aircraft_moved", "has_false_position"]].to_csv(out / "border_trend_test.csv", index=False)

    days = choose_days(ph, atlas)
    tracks = labelled_tracks(con, days, ph, rng)
    tracks.to_parquet(out / "labelled_tracks.parquet", index=False, compression="zstd")
    n = tracks.groupby("scene_id").agg(position_reports=("lat", "size"), aircraft=("aircraft_id", "nunique"), labelled_reports=("on_false_position", "sum"))
    n["labelled_aircraft"] = tracks[tracks["on_false_position"]].groupby("scene_id")["aircraft_id"].nunique()
    sc = days.assign(scene_id=range(1, len(days) + 1)).merge(n.fillna(0).astype(int), on="scene_id")
    sc = sc.rename(columns={"lat": "centre_lat", "lon": "centre_lon"}).round({"centre_lat": 4, "centre_lon": 4})
    sc[["scene_id", "date", "region", "kind", "centre_lat", "centre_lon", "position_reports", "aircraft", "labelled_reports",
        "labelled_aircraft"]].to_csv(out / "scenes.csv", index=False)
    write_docs(out, a.owner)
    for f in sorted(out.glob("*.*")):
        print(f"{f.name:28} {f.stat().st_size / 1e6:8.2f} MB")


if __name__ == "__main__":
    main()
