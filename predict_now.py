"""Live flood-onset risk for today using the trained model.

Usage:
  python predict_now.py --station trishuli_betrawati
  python predict_now.py --station trishuli_betrawati --future-rain   # uses real rain forecast
"""
import os
import warnings
# joblib can't count physical cores on some Windows installs and prints a traceback.
# A CPU limit below the logical count makes it skip that probe entirely.
if os.name == "nt" and "LOKY_MAX_CPU_COUNT" not in os.environ:
    os.environ["LOKY_MAX_CPU_COUNT"] = str(max(1, (os.cpu_count() or 2) - 1))
warnings.filterwarnings("ignore", message="Could not find the number of physical cores")

import argparse
import json
import os
from datetime import date, timedelta

import joblib
import pandas as pd

from config import OUT_DIR, STATIONS
from features import build_features
from fetch_data import fetch_discharge, fetch_rain_recent, merge_daily, rain_box

ROOT = os.path.dirname(os.path.abspath(__file__))


def assess(df, bundle, today):
    """df: daily date/discharge/rain_mm incl. forecast rain after today."""
    H, thr = bundle["horizon"], bundle["danger_level"]
    feats = build_features(df, H, thr, bundle["future_rain"])
    row = feats[feats["date"] == pd.Timestamp(today)]
    if row.empty or pd.isna(row["q"].iloc[0]):
        raise RuntimeError(f"No discharge for {today}; data may lag. Try --date for an earlier day.")
    row = row.iloc[0]
    out = {"date": str(today), "discharge_m3s": round(float(row["q"]), 1),
           "danger_level_m3s": round(thr, 1), "horizon_days": H,
           "rain_last_3d_mm": None if pd.isna(row["rain_3d"]) else round(float(row["rain_3d"]), 1),
           "rain_last_7d_mm": None if pd.isna(row["rain_7d"]) else round(float(row["rain_7d"]), 1),
           "change_1d_pct_of_danger": None if pd.isna(row["dq1"]) else round(float(row["dq1"]) * 100, 1)}
    if not row["below_now"]:
        out.update(status="ABOVE_DANGER_NOW", probability=None, warn=True)
        return out
    missing = [f for f in bundle["features"] if pd.isna(row[f])]
    if missing:
        raise RuntimeError(f"Missing inputs for {today}: {missing}")
    p = float(bundle["model"].predict_proba(row[bundle["features"]].to_frame().T.astype(float))[:, 1][0])
    out.update(status="WARN" if p >= bundle["prob_threshold"] else "NORMAL",
               probability=round(p, 3), alert_threshold=bundle["prob_threshold"],
               warn=p >= bundle["prob_threshold"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--station", required=True)
    ap.add_argument("--future-rain", action="store_true")
    ap.add_argument("--date", help="YYYY-MM-DD (default: yesterday, discharge lags)")
    a = ap.parse_args()
    tag = a.station + ("_futurerain" if a.future_rain else "")
    bundle = joblib.load(os.path.join(OUT_DIR, f"model_{tag}.joblib"))
    st = STATIONS[a.station]
    today = date.fromisoformat(a.date) if a.date else date.today() - timedelta(days=1)
    start = today - timedelta(days=60)
    q = fetch_discharge(st["lat"], st["lon"], str(start), str(today))
    past = (date.today() - start).days
    rain = rain_box(st["lat"], st["lon"], fetch_rain_recent, min(past, 92), bundle["horizon"] + 2)
    res = assess(merge_daily(q, rain), bundle, today)
    res["station"] = st["name"]
    print(json.dumps(res, indent=2))
    with open(os.path.join(OUT_DIR, f"prediction_{tag}.json"), "w") as f:
        json.dump(res, f, indent=2)


if __name__ == "__main__":
    main()
