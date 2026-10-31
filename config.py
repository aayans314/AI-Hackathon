"""Shared settings for Sajag. Edit station coordinates here."""
import os

BUILD = "2026-10-31 07:21"  # shown by doctor.py and the dashboard so you can tell which version is running
ROOT = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv(path):
    """Read KEY=VALUE lines from .env (gitignored) without overriding the environment.
    Handles UTF-8, UTF-8 with BOM (Notepad) and UTF-16 (PowerShell 5 Out-File)."""
    if os.environ.get("SAJAG_NO_DOTENV") or not os.path.exists(path):
        return
    raw = open(path, "rb").read()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig", "replace")
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        for prefix in ("export ", "$env:", "set "):   # lines pasted from a shell still work
            if key.lower().startswith(prefix.lower()):
                key = key[len(prefix):].strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val
            if key == "ANTHROPIC_API_KEY":
                os.environ["SAJAG_KEY_SOURCE"] = ".env"


_load_dotenv(os.path.join(ROOT, ".env"))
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

# Points checked by add_rivers.py (probe picks the grid cell on the main river) override the defaults above.
_POINTS = os.path.join(os.environ.get("SAJAG_DATA") or os.path.join(ROOT, "data"), "station_points.json")
if os.path.exists(_POINTS):
    try:
        import json as _json
        for _k, _v in _json.load(open(_POINTS, encoding="utf-8")).items():
            if _k in STATIONS:
                STATIONS[_k].update(lat=float(_v["lat"]), lon=float(_v["lon"]))
    except (ValueError, KeyError, OSError):
        pass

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

CLAUDE_MODEL = "claude-haiku-5-5"  # default and cheapest current Claude model
# Price per million tokens (input, output), prompts up to 100K tokens (ours are a few thousand).
PRICES_PER_MTOK = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}
# Model and effort per job. "adaptive" = Claude decides how much to think (better answers, more tokens).
TASKS = {
    "triage": {"model": "claude-haiku-5-5", "effort": "medium", "thinking": "adaptive"},
    "alert": {"model": "claude-sonnet-5-5", "effort": "medium", "thinking": "adaptive"},  # better Nepali
    "ping": {"model": "claude-haiku-5-5", "effort": "low", "thinking": "disabled"},
}
CLAUDE_BUDGET_USD = 1.00   # hard cap on total spend recorded by this project; change it here
# Rivers shown in the app. A river becomes clickable once its station has a trained model
# (python add_rivers.py). The flood simulation, arrival times and map are for the Bhotekoshi-Trishuli only.
RIVERS = [
    {"id": "bhotekoshi_trishuli", "name": "Bhotekoshi–Trishuli", "ne": "भोटेकोशी–त्रिशूली", "active": True,
     "station": "trishuli_betrawati"},
    {"id": "bagmati", "name": "Bagmati", "ne": "बागमती", "active": False, "station": "bagmati_kathmandu"},
    {"id": "narayani", "name": "Narayani", "ne": "नारायणी", "active": False, "station": "narayani_devghat"},
    {"id": "koshi", "name": "Koshi", "ne": "कोशी", "active": False, "station": "koshi_chatara"},
    {"id": "karnali", "name": "Karnali", "ne": "कर्णाली", "active": False, "station": "karnali_chisapani"},
]

# Flood simulation (demo). Clock starts 08:30; 1 simulated minute = this many real seconds.
SIM_SECONDS_PER_MINUTE = float(os.environ.get("SAJAG_SIM_SPEED", "2.0"))

# Official login for the demo (not real security). Change it in .env: SAJAG_ADMIN_PASSCODE=...
ADMIN_PASSCODE = os.environ.get("SAJAG_ADMIN_PASSCODE", "sajag")

USAGE_FILE = os.environ.get("SAJAG_USAGE") or os.path.join(ROOT, "data", "claude_usage.json")


def write_json(path, obj, **kw):
    """Write to a temp file, then swap it in, so a reader never sees a half-written file."""
    import json
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, **kw)   # ASCII by default (Nepali as \\u escapes): any reader on Windows can open it
    for attempt in range(5):   # Windows: retry if another process has the file open for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            import time
            time.sleep(0.1 * (attempt + 1))
    os.replace(tmp, path)
