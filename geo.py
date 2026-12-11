"""Shared geography: the India study box, airports and distance helpers."""
from __future__ import annotations

import numpy as np

# Study box (Indian airspace and its borders)
LAT_MIN, LAT_MAX = 6.0, 37.5
LON_MIN, LON_MAX = 68.0, 97.5
# Extra margin so a jump that lands just outside the box is still kept
MARGIN_DEG = 3.0

CELL_DEG = 0.5  # coverage / jamming grid
EARTH_R_KM = 6371.0088
KM_PER_NM = 1.852

# Airports used for airport-level summaries (IATA: name, lat, lon)
AIRPORTS = {
    "DEL": ("Delhi", 28.5562, 77.1000),
    "BOM": ("Mumbai", 19.0896, 72.8656),
    "CCU": ("Kolkata", 22.6547, 88.4467),
    "BLR": ("Bengaluru", 13.1986, 77.7066),
    "HYD": ("Hyderabad", 17.2403, 78.4294),
    "MAA": ("Chennai", 12.9941, 80.1709),
    "LKO": ("Lucknow", 26.7606, 80.8893),
    "ATQ": ("Amritsar", 31.7096, 74.7973),
    "IXJ": ("Jammu", 32.6891, 74.8374),
    "SXR": ("Srinagar", 33.9871, 74.7742),
    "IXC": ("Chandigarh", 30.6735, 76.7885),
    "JAI": ("Jaipur", 26.8242, 75.8122),
    "JDH": ("Jodhpur", 26.2511, 73.0489),
    "AMD": ("Ahmedabad", 23.0772, 72.6347),
    "PNQ": ("Pune", 18.5821, 73.9197),
    "GOI": ("Goa", 15.3808, 73.8314),
    "COK": ("Kochi", 10.1520, 76.4019),
}


def in_box(lat, lon, margin: float = 0.0):
    return (
        (lat >= LAT_MIN - margin) & (lat <= LAT_MAX + margin)
        & (lon >= LON_MIN - margin) & (lon <= LON_MAX + margin)
    )


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_R_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def bearing_deg(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    y = np.sin(lon2 - lon1) * np.cos(lat2)
    x = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(lon2 - lon1)
    return (np.degrees(np.arctan2(y, x)) + 360) % 360


def angle_diff(a, b):
    """Smallest absolute difference between two headings in degrees."""
    d = np.abs((np.asarray(a) - np.asarray(b)) % 360)
    return np.minimum(d, 360 - d)


def cell_of(lat, lon):
    """Lower-left corner of the CELL_DEG grid cell."""
    return np.floor(np.asarray(lat) / CELL_DEG) * CELL_DEG, np.floor(np.asarray(lon) / CELL_DEG) * CELL_DEG


def nearest_airport(lat: float, lon: float, max_nm: float = 60.0):
    best, best_d = None, None
    for code, (_, alat, alon) in AIRPORTS.items():
        d = float(haversine_km(lat, lon, alat, alon)) / KM_PER_NM
        if d <= max_nm and (best_d is None or d < best_d):
            best, best_d = code, d
    return best
