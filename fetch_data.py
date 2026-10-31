"""Fetch river discharge (GloFAS) + rainfall (ERA5) from Open-Meteo. No API key.

Usage:
  python fetch_data.py --smoke                       # 10-day test call, run this first
  python fetch_data.py --probe trishuli_betrawati    # check a station sits on the river
  python fetch_data.py                               # full history, Trishuli (probed and verified)
  python fetch_data.py --stations bagmati_kathmandu  # probe a station first: --probe bagmati_kathmandu
"""
import argparse
import os
import time
from datetime import date, timedelta

import pandas as pd
import requests

from config import (ARCHIVE_URL, FLOOD_URL, FORECAST_URL, HIST_START,
                    RAIN_OFFSETS, STATIONS, TIMEZONE)

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def get_json(url, params, retries=3):
    """GET with retries. Raises with Open-Meteo's own error reason."""
    last = ""
    for i in range(retries):
        try:
            r = requests.get(url, params=params, timeout=90)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, dict) and data.get("error"):
                    raise RuntimeError(f"API error: {data.get('reason')}")
                return data
            try:
                last = r.json().get("reason", r.text[:200])
            except ValueError:
                last = r.text[:200]
            if 400 <= r.status_code < 500 and r.status_code != 429:
                raise RuntimeError(f"HTTP {r.status_code}: {last}")
            print(f"  HTTP {r.status_code}, retrying...")
        except requests.RequestException as e:
            last = str(e)
            print(f"  network error ({e}), retrying...")
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"Failed after {retries} tries: {url} ({last})")


def daily_series(data, var):
    d = data["daily"]
    return pd.DataFrame({"date": pd.to_datetime(d["time"]),
                         var: pd.to_numeric(pd.Series(d[var]), errors="coerce")})


def fetch_discharge(lat, lon, start, end):
    data = get_json(FLOOD_URL, {"latitude": lat, "longitude": lon,
                                "daily": "river_discharge",
                                "start_date": start, "end_date": end})
    return daily_series(data, "river_discharge").rename(
        columns={"river_discharge": "discharge"})


def fetch_rain_archive(lat, lon, start, end):
    data = get_json(ARCHIVE_URL, {"latitude": lat, "longitude": lon,
                                  "daily": "precipitation_sum",
                                  "start_date": start, "end_date": end,
                                  "timezone": TIMEZONE})
    return daily_series(data, "precipitation_sum")


def fetch_rain_recent(lat, lon, past_days, forecast_days):
    """Recent observed + forecast rain (for live prediction)."""
    data = get_json(FORECAST_URL, {"latitude": lat, "longitude": lon,
                                   "daily": "precipitation_sum",
                                   "past_days": past_days,
                                   "forecast_days": forecast_days,
                                   "timezone": TIMEZONE})
    return daily_series(data, "precipitation_sum")


def rain_box(lat, lon, fetcher, *args):
    """Average rainfall over 5 points around the station."""
    frames = []
    for dlat, dlon in RAIN_OFFSETS:
        s = fetcher(round(lat + dlat, 4), round(lon + dlon, 4), *args)
        frames.append(s.set_index("date")["precipitation_sum"])
    box = pd.concat(frames, axis=1).mean(axis=1, skipna=True)
    return box.rename("rain_mm").reset_index()


def merge_daily(q_df, rain_df):
    """Outer-merge on a continuous daily index (gaps stay NaN)."""
    df = pd.merge(q_df, rain_df, on="date", how="outer").sort_values("date")
    full = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    df = df.set_index("date").reindex(full)
    df.index.name = "date"
    return df.reset_index()


def fetch_station(key, start, end_q, end_rain):
    st = STATIONS[key]
    print(f"[{key}] discharge {start} -> {end_q}")
    q = fetch_discharge(st["lat"], st["lon"], start, end_q)
    print(f"[{key}] rainfall (5-point box) {start} -> {end_rain}")
    rain = rain_box(st["lat"], st["lon"], fetch_rain_archive, start, end_rain)
    df = merge_daily(q, rain)
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, f"{key}.csv")
    df.to_csv(path, index=False)
    print(f"[{key}] saved {len(df)} days -> {path}  "
          f"(mean discharge {df['discharge'].mean():.1f} m3/s, "
          f"missing rain days {int(df['rain_mm'].isna().sum())})")
    return df


def probe(key):
    """Mean discharge at the point and 8 neighbours (+-0.05 deg)."""
    st = STATIONS[key]
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=365)
    print(f"Probing {st['name']} ({st['lat']}, {st['lon']}), last 365 days:")
    for dlat in (-0.05, 0.0, 0.05):
        row = []
        for dlon in (-0.05, 0.0, 0.05):
            lat, lon = round(st["lat"] + dlat, 3), round(st["lon"] + dlon, 3)
            q = fetch_discharge(lat, lon, str(start), str(end))
            row.append(f"({lat},{lon}) {q['discharge'].mean():8.1f}")
        print("  " + " | ".join(row))
    print("Centre should be close to the biggest value. If not, edit config.py.")


def smoke():
    key = next(iter(STATIONS))
    st = STATIONS[key]
    end = date.today() - timedelta(days=10)
    start = end - timedelta(days=9)
    q = fetch_discharge(st["lat"], st["lon"], str(start), str(end))
    r = fetch_rain_archive(st["lat"], st["lon"], str(start), str(end))
    print(merge_daily(q, r).to_string(index=False))
    print("SMOKE TEST OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stations", default="trishuli_betrawati")  # others: run --probe first
    ap.add_argument("--start", default=HIST_START)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--probe")
    a = ap.parse_args()
    if a.smoke:
        return smoke()
    if a.probe:
        return probe(a.probe)
    end_q = str(date.today() - timedelta(days=1))
    end_rain = str(date.today() - timedelta(days=7))  # ERA5 archive lags ~5 days
    for key in a.stations.split(","):
        key = key.strip()
        if key not in STATIONS:
            raise SystemExit(f"Unknown station '{key}'. Options: {list(STATIONS)}")
        fetch_station(key, a.start, end_q, end_rain)


if __name__ == "__main__":
    main()
