import numpy as np
import pandas as pd

import geo
from detect import jamming, phantom, spoofing
from eval import synthetic

PHANTOM = (29.10, 77.60)


def _spoofed(seed=3):
    df = synthetic.inject(synthetic.clean_tracks(n_aircraft=30, minutes=40, seed=seed), phantom=PHANTOM, seed=seed)
    return df


def test_clean_tracks_have_no_jumps():
    df = synthetic.clean_tracks(n_aircraft=20, minutes=30)
    assert spoofing.jumps(df).empty


def test_jumps_land_on_phantom_and_cluster():
    df = _spoofed()
    j = spoofing.jumps(df)
    assert not j.empty
    ph = phantom.phantom_points(j)
    assert len(ph) >= 1
    top = ph.sort_values("aircraft", ascending=False).iloc[0]
    assert geo.haversine_km(top["lat"], top["lon"], *PHANTOM) < 2
    jumped = df[(df["label"] == 1) & ~df["inject"].str.endswith(":drift")]
    victims = jumped["hex"].nunique()
    assert top["aircraft"] == victims
    assert top["frozen_share"] > 0.4  # the jump out lands and stays; the jump back does not


def test_nic_high_spoofing_invisible_to_jamming_but_caught_by_rules():
    df = _spoofed(seed=5)
    df["nic"] = 8  # no NIC drop anywhere
    cells = jamming.cell_hours(df)
    assert not cells["flagged"].any()
    assert len(phantom.phantom_points(spoofing.jumps(df))) >= 1


def test_jamming_flags_low_nic_cell():
    df = synthetic.clean_tracks(n_aircraft=30, minutes=20, radius_km=20)
    # degraded for part of the hour only, so they are not dropped as chronic low-NIC aircraft
    hit = df["hex"].isin(df["hex"].unique()[:10]) & (df["ts"] < df["ts"].min() + pd.Timedelta(minutes=6))
    df.loc[hit, "nic"] = 0
    cells = jamming.cell_hours(df)
    assert cells["flagged"].any()
    ev = jamming.events(cells)
    assert len(ev) >= 1 and geo.haversine_km(ev["lat"].iloc[0], ev["lon"].iloc[0], 28.5562, 77.1) < 60


def test_chronic_low_nic_aircraft_do_not_flag_jamming():
    df = synthetic.clean_tracks(n_aircraft=30, minutes=20, radius_km=20)
    df.loc[df["hex"].isin(df["hex"].unique()[:10]), "nic"] = 0  # low all the time: avionics
    assert not jamming.cell_hours(df)["flagged"].any()


def test_stationary_entries_catch_victims_that_arrive_after_a_gap():
    df = _spoofed(seed=3)
    # drop the two minutes before each spoofed window, so there is no jump to flag
    starts = df[df["label"] == 1].groupby("hex")["ts"].min()
    gap = pd.Series(False, index=df.index)
    for h, t0 in starts.items():
        gap |= (df["hex"] == h) & (df["ts"] < t0) & (df["ts"] >= t0 - pd.Timedelta(minutes=3))
    df = df[~gap]
    e = spoofing.entries(df)
    ph = phantom.phantom_points(e)
    top = ph.sort_values("aircraft", ascending=False).iloc[0]
    assert geo.haversine_km(top["lat"], top["lon"], *PHANTOM) < 2
    jumped = df[(df["label"] == 1) & ~df["inject"].str.endswith(":drift")]["hex"].nunique()
    victims = df.loc[df["label"] == 1, "hex"].nunique()
    # every teleported victim, plus drift victims that reach the phantom and sit there
    assert jumped <= top["aircraft"] <= victims


def test_slow_jets_on_a_moving_phantom_orbit_cluster_at_its_centre():
    """Delhi phase 1 shape: victims trace the same 3 km orbit at ~97 kt with NIC 8."""
    df = synthetic.clean_tracks(n_aircraft=12, minutes=30, seed=11)
    df["actype"] = "A20N"
    centre, r_km = (29.096, 77.606), 3.0
    victims = df["hex"].unique()[:5]
    for k, h in enumerate(victims):
        sel = df.index[(df["hex"] == h) & (df["ts"] >= df["ts"].min() + pd.Timedelta(minutes=5 + k))][:60]
        # each victim joins the orbit at a different angle, after a 3-minute gap
        ang = np.radians(72 * k + np.arange(len(sel)) * 5 * 97 * 1.852 / 3600 / r_km * 180 / np.pi)
        df.loc[sel, "lat"] = centre[0] + r_km / 111.2 * np.cos(ang)
        df.loc[sel, "lon"] = centre[1] + r_km / (111.2 * np.cos(np.radians(centre[0]))) * np.sin(ang)
        df.loc[sel, "gs"] = 97.0
        df = df.drop(
            df.index[
                (df["hex"] == h)
                & (df["ts"] < df.loc[sel[0], "ts"])
                & (df["ts"] >= df.loc[sel[0], "ts"] - pd.Timedelta(minutes=3))
            ]
        )
    e = spoofing.entries(df)
    assert set(e.loc[e["kind"] == "slow", "hex"]) == set(victims)
    ph = phantom.phantom_points(e)
    top = ph.sort_values("aircraft", ascending=False).iloc[0]
    assert top["aircraft"] == len(victims)
    assert geo.haversine_km(top["lat"], top["lon"], *centre) < 2.5


def test_slow_light_aircraft_are_ignored():
    df = synthetic.clean_tracks(n_aircraft=6, minutes=10, seed=12)
    df["actype"] = "DA40"
    df["gs"] = 95.0
    assert spoofing.slow_runs(df).empty


def test_category_decides_before_type():
    from detect.spoofing import fast_aircraft

    assert fast_aircraft(None, "A5")  # heavy with unknown type counts
    assert fast_aircraft("A20N", "A3")
    assert not fast_aircraft("A20N", "A7")  # category says rotorcraft: trust it
    assert not fast_aircraft(None, "A1")
    assert fast_aircraft("C56X", "A2")  # small: needs a jet type
    assert not fast_aircraft("AT76", "A2")
    assert fast_aircraft("A21N", None)  # files without the column fall back to type
    assert not fast_aircraft(None, None)


def test_unknown_type_heavy_is_caught_by_category():
    df = synthetic.clean_tracks(n_aircraft=4, minutes=5, seed=13)
    df["actype"] = None
    df["category"] = "A5"
    df["gs"] = 20.0
    assert spoofing.slow_runs(df)["hex"].nunique() == 4


def test_taxiing_heavies_at_an_airport_are_not_slow_runs():
    """Bengaluru case: transponders say airborne while taxiing at ~2,900 ft field elevation."""
    df = synthetic.clean_tracks(n_aircraft=5, minutes=5, seed=14, centre=(13.1986, 77.7066), radius_km=1)
    df["category"], df["actype"], df["gs"] = "A5", "B77W", 20.0
    df["alt_baro"], df["alt_geom"] = 2900, 2950
    rng = np.random.default_rng(0)  # taxiing: positions stay on the airfield
    df["lat"] = 13.1986 + rng.normal(0, 0.003, len(df))
    df["lon"] = 77.7066 + rng.normal(0, 0.003, len(df))
    parked = df.iloc[:40].copy()
    parked["ground"], parked["alt_baro"], parked["hex"] = True, pd.NA, "gnd001"
    df = pd.concat([df, parked], ignore_index=True)
    assert spoofing.slow_runs(df).empty
    # the same slow reports 6,000 ft above the field are not taxiing
    df.loc[~df["ground"], "alt_baro"] = 8900
    df.loc[~df["ground"] & (df.index % 7 == 0), "alt_baro"] = 2900  # some low fixes set the floor
    assert spoofing.slow_runs(df)["hex"].nunique() >= 4


def test_slow_final_approach_is_not_spoofing_but_10_kt_over_an_airport_is():
    """A jet 9 km out on final at 100 kt into a headwind vs a spoofed 10 kt at the same spot."""
    df = synthetic.clean_tracks(n_aircraft=4, minutes=3, seed=15)
    df["category"], df["actype"] = "A3", "A20N"
    rng = np.random.default_rng(1)
    df["lat"] = 17.2403 + rng.normal(0, 0.002, len(df))
    df["lon"] = 78.4294 + 0.085 + rng.normal(0, 0.002, len(df))  # ~9 km east of the field
    df["alt_baro"], df["gs"] = 3500, 100.0
    gnd = df.iloc[:20].copy()
    gnd["ground"], gnd["hex"], gnd["lon"] = True, "gnd002", 78.4294
    df = pd.concat([df, gnd], ignore_index=True)
    assert spoofing.slow_runs(df).empty
    df.loc[~df["ground"], "gs"] = 10.0
    assert spoofing.slow_runs(df)["hex"].nunique() == 4
