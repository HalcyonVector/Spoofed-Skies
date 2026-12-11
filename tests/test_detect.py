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
    df.loc[df["hex"].isin(df["hex"].unique()[:10]), "nic"] = 0
    cells = jamming.cell_hours(df)
    assert cells["flagged"].any()
    ev = jamming.events(cells)
    assert len(ev) >= 1 and geo.haversine_km(ev["lat"].iloc[0], ev["lon"].iloc[0], 28.5562, 77.1) < 60
