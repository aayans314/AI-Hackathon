"""Add more rivers to the dashboard: probe, download, train and forecast each station in one go.
Needs internet (Open-Meteo, no key). About 1-2 minutes per river.

  python add_rivers.py                          # Bagmati, Narayani, Koshi, Karnali
  python add_rivers.py --only koshi_chatara     # just one
Picks the grid cell with the most water within +-0.05 deg (the main river), saves it to
data/station_points.json, then runs fetch_data -> train_forecast -> predict_now for that station."""
import argparse
import json
import os
import subprocess
import sys
from datetime import date, timedelta

import config
from config import RIVERS, ROOT, STATIONS
from fetch_data import fetch_discharge

POINTS = config._POINTS


def probe_best(key, step=0.05):
    """Mean discharge over the last year on a 3x3 grid; return the best cell and the grid."""
    st = STATIONS[key]
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=365)
    grid = []
    for dlat in (-step, 0.0, step):
        for dlon in (-step, 0.0, step):
            lat, lon = round(st["lat"] + dlat, 3), round(st["lon"] + dlon, 3)
            q = fetch_discharge(lat, lon, str(start), str(end))["discharge"].mean()
            grid.append((float(q) if q == q else 0.0, lat, lon))
    return max(grid), grid


def save_point(key, lat, lon):
    pts = json.load(open(POINTS, encoding="utf-8")) if os.path.exists(POINTS) else {}
    pts[key] = {"lat": lat, "lon": lon}
    os.makedirs(os.path.dirname(POINTS), exist_ok=True)
    json.dump(pts, open(POINTS, "w", encoding="utf-8"), indent=1)


def run(args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    return r.returncode, r.stdout + r.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="one station key, e.g. koshi_chatara")
    a = ap.parse_args()
    keys = [a.only] if a.only else [r["station"] for r in RIVERS if not r["active"] and r.get("station")]
    if a.only and a.only not in STATIONS:
        raise SystemExit(f"Unknown station '{a.only}'. Options: {list(STATIONS)}")
    done = []
    for key in keys:
        print(f"\n=== {STATIONS[key]['name']} ===")
        try:
            (q, lat, lon), grid = probe_best(key)
        except Exception as e:
            print(f"  probe failed ({e}). Check the internet and try again: python add_rivers.py --only {key}")
            continue
        print("  probe (mean m3/s last year): " + ", ".join(f"{g[0]:.0f}" for g in grid))
        if q < 5:
            print(f"  only {q:.1f} m3/s at best: this point is not on a big river. Skipped (edit config.py).")
            continue
        save_point(key, lat, lon)
        print(f"  using ({lat}, {lon}), mean {q:.0f} m3/s")
        for label, args in (("download 1990-now", ["fetch_data.py", "--stations", key]),
                            ("train", ["train_forecast.py", "--station", key]),
                            ("today's forecast", ["predict_now.py", "--station", key])):
            print(f"  {label}...", flush=True)
            code, log = run(args)
            if code != 0:
                print("  FAILED:\n" + log[-800:])
                break
        else:
            m = json.load(open(os.path.join(config.OUT_DIR, f"metrics_{key}.json"), encoding="utf-8"))
            p = json.load(open(os.path.join(config.OUT_DIR, f"prediction_{key}.json"), encoding="utf-8"))
            ev = m.get("model_events", {})
            done.append((STATIONS[key]["name"], p["status"], p["discharge_m3s"], p["danger_level_m3s"],
                         f"{ev.get('warned')}/{ev.get('total')}"))
    print("\n=== Summary ===")
    for name, status, qn, dl, caught in done:
        print(f"  {name:<28} {status:<9} now {qn:>7.0f} m3/s, danger {dl:>7.0f}, caught {caught} past floods")
    if done:
        print("Restart the web app (Ctrl+C, then python server.py) to see these rivers.")


if __name__ == "__main__":
    main()
