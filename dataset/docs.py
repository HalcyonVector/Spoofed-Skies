"""Column descriptions, data dictionary and Kaggle metadata for the public dataset."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
TITLE = "India GNSS Spoofing and Jamming from ADS-B"
SUBTITLE = "False GPS positions around India, 2023 to {year}, with labelled tracks"  # Kaggle allows 20 to 80 characters
FIR = "Airspace region (FIR) code, from community-maintained boundaries"
SIDE = "india, border (within 10 km of India's airspace boundary) or outside"
CELL = "{} edge of the 0.5 degree grid cell"

FILES = {
    "false_positions.csv": (
        "One row per false position per day: a spot where at least three different aircraft were wrongly shown.",
        {
            "false_position_id": "Identifier, used in entries and labelled_tracks",
            "site_id": "Recurring place it belongs to, see sites.csv",
            "date": "UTC date",
            "start_utc": "First aircraft shown there",
            "end_utc": "Last aircraft shown there",
            "lat": "Latitude of the cluster centre",
            "lon": "Longitude of the cluster centre",
            "region": "west (western border), delhi, hyderabad, myanmar or other",
            "fir": FIR,
            "side": SIDE,
            "boundary_km": "Distance to India's airspace boundary, km",
            "aircraft": "Different aircraft shown there",
            "entries": "Flagged entries, see entries.parquet. One aircraft can have several",
            "held_share": "Share of entries where the aircraft stayed at the spot",
            "nic_ok_share": "Share of entries where NIC never fell below 7",
            "alt_min_ft": "Lowest reported altitude",
            "alt_max_ft": "Highest reported altitude",
            "origin_spread_km": "How far apart the aircraft were before they were moved, km. Empty when unknown",
        },
    ),
    "sites.csv": (
        "Places where false positions were found, with coverage-adjusted rates.",
        {
            "site_id": "Identifier",
            "name": "Distance and direction from a nearby town",
            "lat": "Median latitude",
            "lon": "Median longitude",
            "fir": FIR,
            "side": SIDE,
            "boundary_km": "Distance to India's airspace boundary, km",
            "days_active": "Days with a false position here",
            "first_date": "First day seen",
            "last_date": "Last day seen",
            "aircraft_total": "Aircraft shown here, summed over days",
            "observed_days": "Days its surrounding airspace was well covered",
            "active_observed_days": "Well-covered days with a false position",
            "rate": "active_observed_days / observed_days. Empty under 100 observed days",
        },
    ),
    "entries.parquet": (
        "One row per flagged entry of an aircraft at a false position.",
        {
            "false_position_id": "See false_positions.csv",
            "date": "UTC date",
            "aircraft_id": "Random number, valid within this file and date only",
            "time_utc": "Start of the entry",
            "sign": "What gave it away: jump, held (stayed still) or slow (too slow for a jet at that height)",
            "from_lat": "Last position before it, if recent",
            "from_lon": "Last position before it, if recent",
            "lat": "False latitude",
            "lon": "False longitude",
            "alt_baro_ft": "Barometric altitude, which does not depend on GPS",
            "ground_speed_kt": "Reported ground speed",
            "jump_km": "Distance moved, km",
            "jump_kt": "Speed needed for that move, for jumps only",
            "nic_before": "NIC before (GPS quality, 0 to 11)",
            "nic_during": "Lowest NIC at the false position",
            "held_s": "Seconds spent there",
        },
    ),
    "events.csv": (
        "Jamming, spoofing and mixed events. Raw counts, not corrected for coverage.",
        {
            "event_id": "Identifier, unique together with date",
            "date": "UTC date",
            "start_utc": "Start",
            "end_utc": "End",
            "type": "jamming, spoofing or mixed (both close together)",
            "lat": "Where the affected aircraft were",
            "lon": "Where the affected aircraft were",
            "false_lat": "False position, empty for jamming",
            "false_lon": "False position, empty for jamming",
            "nearest_airport": "IATA code of a nearby major airport, if any",
            "aircraft_count": "Aircraft affected",
            "min_nic": "Lowest NIC seen",
            "score": "Event size. Comparable only within one type",
            "fir": FIR,
            "side": SIDE,
            "boundary_km": "Distance to India's airspace boundary, km",
        },
    ),
    "daily_summary.csv": (
        "One row per calendar day, including the day without an archive.",
        {
            "date": "UTC date",
            "position_reports": "Reports stored for the study area",
            "aircraft": "Different aircraft",
            "flight_hours": "Observed flight-hours",
            "false_positions": "False positions found",
            "jamming_events": "Jamming events",
            "spoofing_events": "Spoofing events",
            "mixed_events": "Mixed events",
            **{
                f"{r}_status": f"{n}: false_position, covered_none_found, unknown (too little coverage) or no_data"
                for r, n in (
                    ("west", "Western border"),
                    ("delhi", "Delhi and Meerut"),
                    ("hyderabad", "Hyderabad"),
                    ("myanmar", "Myanmar"),
                )
            },
        },
    ),
    "border_trend_test.csv": (
        "The equal-traffic test: each well-covered western border day, cut down to a real early day's traffic and searched again.",
        {
            "date": "UTC date",
            "period": "early (12 Dec 2023 to 19 Feb 2024) or later (12 Mar 2025 to 10 Dec 2026). Not extended by the monthly updates",
            "variant": "as_recorded, uniform (same amount of traffic) or footprint (same traffic by area, height and hour)",
            "repeat": "Random repeat, 0 to 2",
            "matched_to_date": "Early day it was cut down to",
            "aircraft": "Aircraft left",
            "aircraft_hours": "Aircraft-hours left",
            "position_reports": "Reports left",
            "false_positions": "Border false positions found",
            "aircraft_moved": "Aircraft shown at them",
            "has_false_position": "Whether any was found",
        },
    ),
    "jamming_cells.parquet": (
        "Hourly GPS quality per grid cell, for cells with at least five aircraft.",
        {
            "hour_utc": "Start of the hour",
            "cell_lat": CELL.format("Southern"),
            "cell_lon": CELL.format("Western"),
            "aircraft": "Aircraft reporting NIC",
            "aircraft_degraded": "Of those, with a median NIC under 7",
            "degraded_share": "aircraft_degraded / aircraft",
            "flagged": "Marked as jamming: 2% or more degraded and at least two aircraft degraded",
        },
    ),
    "coverage.parquet": (
        "How well each grid cell was observed each day. Use this before comparing days.",
        {
            "date": "UTC date",
            "cell_lat": CELL.format("Southern"),
            "cell_lon": CELL.format("Western"),
            "expected_aircraft_hours": "What normally flies there",
            "seen_aircraft_hours": "What was seen, capped hour by hour at the expected value",
            "completeness": "seen / expected",
            "status": "observed, unknown (too little seen) or sparse (too little normally flies there)",
            "fir": FIR,
        },
    ),
    "scenes.csv": (
        "The 60 days in labelled_tracks: 40 with false positions and 20 quiet ones.",
        {
            "scene_id": "Identifier",
            "date": "UTC date",
            "region": "west, delhi or hyderabad",
            "kind": "spoofed or quiet",
            "centre_lat": "Centre of the scene",
            "centre_lon": "Centre of the scene",
            "position_reports": "Rows in labelled_tracks",
            "aircraft": "Aircraft",
            "labelled_reports": "Rows marked as false",
            "labelled_aircraft": "Aircraft with at least one false row",
        },
    ),
    "labelled_tracks.parquet": (
        "Full-rate tracks within 300 km of each scene centre, with every report marked true or false.",
        {
            "scene_id": "See scenes.csv",
            "date": "UTC date",
            "aircraft_id": "Random number, valid within this scene only",
            "seconds_utc": "Seconds since 00:00 UTC",
            "lat": "Reported latitude",
            "lon": "Reported longitude",
            "alt_baro_ft": "Barometric altitude, which does not depend on GPS",
            "alt_gnss_ft": "GPS altitude, which can be false too",
            "ground_speed_kt": "Reported ground speed",
            "track_deg": "Reported direction",
            "vertical_rate_fpm": "Climb or descent, feet per minute",
            "nic": "Position quality the aircraft claims, 0 to 11. Under 7 is poor",
            "nacp": "Position accuracy category",
            "sil": "Integrity level",
            "category": "Emitter category, for example A3 large, A5 heavy",
            "on_false_position": "Label: this report is at a false position",
            "false_position_id": "Which one, empty when not",
        },
    ),
}


def _type(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if pd.api.types.is_integer_dtype(s):
        return "integer"
    if pd.api.types.is_numeric_dtype(s):
        return "number"
    return (
        "datetime"
        if s.name in ("date", "first_date", "last_date", "matched_to_date") or str(s.name).endswith("_utc")
        else "string"
    )


def write_docs(out: Path, owner: str, end: str, points: int) -> None:
    last = pd.Timestamp(end)
    subtitle = SUBTITLE.format(year=last.year)
    body = (
        (HERE / "DESCRIPTION.md")
        .read_text(encoding="utf8")
        .replace("{end}", f"{last.day} {last:%B %Y}")
        .replace("{points}", f"{points / 1e9:.2f}")
    )
    dic, res = ["# Data dictionary\n"], []
    for name, (about, cols) in FILES.items():
        df = pd.read_csv(out / name) if name.endswith(".csv") else pd.read_parquet(out / name)
        assert list(df.columns) == list(cols), (name, set(df.columns) ^ set(cols))
        assert not {"hex", "reg", "hexes", "actype"} & set(df.columns)
        dic.append(
            f"\n## {name}\n\n{about} {len(df):,} rows.\n\n| Column | Type | Meaning |\n|---|---|---|\n"
            + "\n".join(f"| `{c}` | {_type(df[c])} | {d} |" for c, d in cols.items())
            + "\n"
        )
        res.append(
            {
                "path": name,
                "description": about,
                # Kaggle's upload tool sends these column descriptions but Kaggle did not store them (tried December 2026,
                # with and without types), so they have to be entered on the website.
                # Filling in sites.csv was enough for full marks. Check it again after publishing a new version.
                "schema": {"fields": [{"name": c, "description": d, "type": _type(df[c])} for c, d in cols.items()]},
            }
        )
    res.append({"path": "DATA_DICTIONARY.md", "description": "What every column in every file means."})
    (out / "DATA_DICTIONARY.md").write_text("".join(dic), encoding="utf8")
    meta = {
        "title": TITLE,
        "id": f"{owner}/india-gnss-spoofing-ads-b",
        "subtitle": subtitle,
        "description": body,
        "licenses": [{"name": "ODbL-1.0"}],
        "keywords": ["aviation", "india", "geospatial analysis", "time series analysis", "signal processing"],
        "expectedUpdateFrequency": "monthly",
        "userSpecifiedSources": "adsb.lol globe history (https://github.com/adsblol/globe_history_2026), ODbL 1.0. Airspace codes: VATSpy Data Project, CC BY-SA 4.0.",
        "resources": res,
    }
    assert 6 <= len(TITLE) <= 50 and 20 <= len(subtitle) <= 80
    (out / "dataset-metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf8")
