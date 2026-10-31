"""Shared settings for Sajag. Edit station coordinates here."""
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
# Tests set SAJAG_OUT to a temp folder so they never touch your real results.
OUT_DIR = os.environ.get("SAJAG_OUT") or os.path.join(ROOT, "outputs")

# River points. Coordinates must sit ON the river (GloFAS grid is ~5 km).
# Run `python fetch_data.py --probe <station>` to check a point.
# Verified: trishuli_betrawati (probe 31 Oct: 193.6 m3/s, largest in its row). Others: NOT probed yet.
STATIONS = {
    "trishuli_betrawati": {"name": "Trishuli @ Betrawati", "lat": 27.97, "lon": 85.14},
    "narayani_devghat":   {"name": "Narayani @ Devghat",   "lat": 27.71, "lon": 84.43},
    "bagmati_kathmandu":  {"name": "Bagmati @ Chobhar (KTM)", "lat": 27.66, "lon": 85.29},
    "koshi_chatara":      {"name": "Koshi @ Chatara",      "lat": 26.86, "lon": 87.16},
    "karnali_chisapani":  {"name": "Karnali @ Chisapani",  "lat": 28.64, "lon": 81.29},
}

# Rainfall = average of 5 points around the station (ERA5 grid is ~0.25 deg).
RAIN_OFFSETS = [(0.0, 0.0), (0.25, 0.0), (-0.25, 0.0), (0.0, 0.25), (0.0, -0.25)]

HIST_START = "1990-01-01"
TRAIN_END = "2013-12-31"   # train: 1990-2013
VAL_END = "2016-12-31"     # validation: 2014-2016 (picks alert threshold)
                           # test: 2017 onward (never seen in training)
HORIZON_DAYS = 3           # predict danger in the next 1-3 days
DANGER_PCTL = 99           # "danger level" = 99th percentile of training discharge

FLOOD_URL = "https://flood-api.open-meteo.com/v1/flood"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEZONE = "Asia/Kathmandu"

CLAUDE_MODEL = "claude-haiku-5-5"  # fast + cheap model for extraction
