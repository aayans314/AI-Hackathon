"""Surge arrival times down the Bhotekoshi-Trishuli, calibrated on observed 26 Aug 2026 times.

Not a hydraulic model: it re-uses how fast the real 2026 surge travelled between places
where its arrival was reported, and interpolates by river distance in between.

Usage:
  python surge_eta.py                          # replay 26 Aug 2026 (surge at border 08:40)
  python surge_eta.py --at Betrawati --time 14:05
  python surge_eta.py --satellite-hours 18     # what-if: blockage spotted from space 18 h before breach
"""
import argparse
import json
import os
from datetime import datetime, timedelta

from config import OUT_DIR, write_json

ROOT = os.path.dirname(os.path.abspath(__file__))

# (place, approx river km below Rasuwagadhi, observed arrival 26 Aug 2026 or None)
# Observed: border gauge 08:40 and Syaphrubesi destroyed by 08:50 (Spotlight Nepal, 28 Aug),
# Betrawati 09:20 (same), Devghat 15:20 (askmeaboutnepal, 29 Aug).
# River km are APPROXIMATE (map estimate) -> times between observed points are estimates.
CHECKPOINTS = [
    ("Rasuwagadhi (border)", 0, "08:40"),
    ("Timure", 3, None),
    ("Syaphrubesi", 15, "08:50"),
    ("Betrawati", 45, "09:20"),
    ("Trishuli Bazar", 55, None),
    ("Galchhi", 85, None),
    ("Malekhu", 105, None),
    ("Muglin", 140, None),
    ("Devghat", 175, "15:20"),
]
DAY = "2026-08-26"


def minutes_after_border():
    """Minutes from border to each place: exact at observed points, linear in km between them."""
    obs = [(km, datetime.fromisoformat(f"{DAY}T{t}")) for _, km, t in CHECKPOINTS if t]
    t0 = obs[0][1]
    anchors = [(km, (t - t0).total_seconds() / 60) for km, t in obs]
    out = {}
    for name, km, t in CHECKPOINTS:
        for (k1, m1), (k2, m2) in zip(anchors, anchors[1:]):
            if k1 <= km <= k2:
                out[name] = (m1 + (m2 - m1) * (km - k1) / (k2 - k1), t is not None)
                break
    return out


def eta_table(at, time_str, satellite_hours=0.0):
    offs = minutes_after_border()
    if at not in offs:
        raise SystemExit(f"Unknown place '{at}'. Options: {list(offs)}")
    t_detect = datetime.fromisoformat(f"{DAY}T{time_str}")
    t_border = t_detect - timedelta(minutes=offs[at][0])
    rows = []
    for name, km, _ in CHECKPOINTS:
        m, observed = offs[name]
        arrive = t_border + timedelta(minutes=m)
        warn = (arrive - t_detect).total_seconds() / 60
        if warn < 0:
            continue  # already hit before detection
        rows.append({"place": name, "river_km": km, "eta": arrive.strftime("%H:%M"),
                     "warning_min": round(warn), "basis": "observed 26 Aug" if observed else "estimated",
                     "warning_if_satellite_min": round(warn + satellite_hours * 60) if satellite_hours else None})
    return rows


def silent_station_check(readings, expected_every_min=15, now=None):
    """Gauges were destroyed before crossing thresholds. A gauge that stops reporting
    during a flood-risk period is itself an alarm. readings: list of 'HH:MM' times."""
    if not readings:
        return None
    last = datetime.fromisoformat(f"{DAY}T{readings[-1]}")
    now = datetime.fromisoformat(f"{DAY}T{now}") if now else last
    gap = (now - last).total_seconds() / 60
    return {"last_report": readings[-1], "silent_min": round(gap),
            "alarm": gap > 2 * expected_every_min}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--at", default="Rasuwagadhi (border)")
    ap.add_argument("--time", default="08:40")
    ap.add_argument("--satellite-hours", type=float, default=0.0)
    a = ap.parse_args()
    rows = eta_table(a.at, a.time, a.satellite_hours)
    print(f"Surge detected at {a.at} {a.time}. Warning time for places downstream:")
    print(f"{'place':<22}{'km':>5}{'ETA':>7}{'warning':>10}  basis")
    for r in rows:
        h, m = divmod(r["warning_min"], 60)
        extra = ""
        if r["warning_if_satellite_min"] is not None:
            sh, sm = divmod(r["warning_if_satellite_min"], 60)
            extra = f"   | with satellite: {sh}h{sm:02d}m"
        print(f"{r['place']:<22}{r['river_km']:>5}{r['eta']:>7}{h:>5}h{m:02d}m  {r['basis']}{extra}")
    chk = silent_station_check(["08:40"], now="09:15")  # real last report 08:40 (1.62 m)
    print(f"\nRasuwagadhi gauge last reported {chk['last_report']}, silent {chk['silent_min']} min "
          f"by 09:15 -> {'ALARM: station went silent during risk period' if chk['alarm'] else 'ok'}"
          f" (assumes it reports every 15 min)")
    if a.satellite_hours:
        print(f"'with satellite' = time since the blockage became visible ({a.satellite_hours:g} h before breach,"
              f" IRDR estimate 18-19 h). It warns that a breach MAY come, not when.")
    print("Not a hydraulic model. km between observed points are approximate.")
    out = OUT_DIR
    os.makedirs(out, exist_ok=True)
    write_json(os.path.join(out, "surge_eta.json"),
               {"detected_at": a.at, "time": a.time, "satellite_hours": a.satellite_hours, "rows": rows}, indent=2)


if __name__ == "__main__":
    main()
