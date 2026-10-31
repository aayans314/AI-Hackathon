"""Train a model that predicts: river is below danger level today, will it cross
in the next HORIZON_DAYS days? Time-based split, compared against a rain-only rule.

Usage:
  python train_forecast.py --station trishuli_betrawati
  python train_forecast.py --station trishuli_betrawati --future-rain   # assumes a perfect rain forecast (optimistic)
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

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import (average_precision_score, fbeta_score,
                             precision_score, recall_score, roc_auc_score)

from config import DANGER_PCTL, HORIZON_DAYS, OUT_DIR, STATIONS, TRAIN_END, VAL_END
from features import build_features, feature_list

ROOT = os.path.dirname(os.path.abspath(__file__))


def make_model():
    return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05,
                                          max_leaf_nodes=15, l2_regularization=1.0,
                                          class_weight="balanced", random_state=0)


def pick_prob_threshold(y, p, grid=None):
    """Cutoff maximising F2 (recall counts double: missing a flood is worse)."""
    if grid is None:
        grid = np.arange(0.05, 0.96, 0.05)
    if y.sum() == 0:
        return float(grid[len(grid) // 2]), None
    scores = [fbeta_score(y, (p >= t).astype(int), beta=2, zero_division=0) for t in grid]
    i = int(np.argmax(scores))
    return float(grid[i]), float(scores[i])


def scores(y, pred, p=None):
    s = {"precision": float(precision_score(y, pred, zero_division=0)),
         "recall": float(recall_score(y, pred, zero_division=0))}
    if p is not None and 0 < y.sum() < len(y):
        s["pr_auc"] = float(average_precision_score(y, p))
        s["roc_auc"] = float(roc_auc_score(y, p))
    return s


def event_eval(raw, test_rows, warn_col, horizon, threshold, start):
    """For each flood onset in test period: was it warned, and how early?"""
    s = raw.set_index("date")["discharge"].asfreq("D")
    onsets = s.index[(s >= threshold) & (s.shift(1) < threshold) & (s.index > start)]
    warn = test_rows.set_index("date")[warn_col]
    events = []
    for e in onsets:
        window = warn[(warn.index >= e - pd.Timedelta(days=horizon)) & (warn.index < e)]
        hit = window[window]
        lead = int((e - hit.index.min()).days) if len(hit) else 0
        first = not any(x.year == e.year for x in onsets if x < e)
        events.append({"date": str(e.date()), "warned": bool(len(hit)), "lead_days": lead,
                       "first_of_season": first})
    return events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--station", required=True)
    ap.add_argument("--future-rain", action="store_true")
    a = ap.parse_args()
    H = HORIZON_DAYS

    raw = pd.read_csv(os.path.join(ROOT, "data", f"{a.station}.csv"), parse_dates=["date"])
    raw = raw.dropna(subset=["discharge"])
    thr = float(np.nanpercentile(raw.loc[raw["date"] <= TRAIN_END, "discharge"], DANGER_PCTL))
    F = feature_list(H, a.future_rain)

    feats = build_features(raw, H, thr, a.future_rain)
    rows = feats[feats["below_now"]].dropna(subset=F + ["label"]).copy()
    rows["label"] = rows["label"].astype(int)
    tr = rows[rows["date"] <= TRAIN_END]
    va = rows[(rows["date"] > TRAIN_END) & (rows["date"] <= VAL_END)]
    te = rows[rows["date"] > VAL_END]
    print(f"Danger level (p{DANGER_PCTL} of training discharge): {thr:.1f} m3/s")
    print(f"Rows  train {len(tr)} (pos {tr.label.sum()})  val {len(va)} (pos {va.label.sum()})  "
          f"test {len(te)} (pos {te.label.sum()})")
    if tr.label.sum() < 10:
        print("WARNING: fewer than 10 positive training days; results will be noisy.")

    m = make_model().fit(tr[F], tr["label"])
    pt, f2 = pick_prob_threshold(va["label"].values, m.predict_proba(va[F])[:, 1])
    print(f"Alert threshold from validation: p >= {pt:.2f} (F2={f2})")

    m = make_model().fit(pd.concat([tr, va])[F], pd.concat([tr, va])["label"])
    te = te.copy()
    te["prob"] = m.predict_proba(te[F])[:, 1]
    te["warn"] = te["prob"] >= pt

    # Baseline: warn when 3-day rain exceeds its training 95th percentile.
    rain_cut = float(np.nanpercentile(tr["rain_3d"], 95))
    te["warn_base"] = te["rain_3d"] >= rain_cut

    # Baseline 2 (persistence): warn when the river is already near danger level.
    # Cutoff picked on validation with the same F2 rule, so the comparison is fair.
    q_cut, _ = pick_prob_threshold(va["label"].values, va["q_rel"].values, np.arange(0.50, 1.0, 0.01))
    te["warn_persist"] = te["q_rel"] >= q_cut
    print(f"Persistence baseline: warn when discharge >= {q_cut:.2f} x danger level")

    years = max((te["date"].max() - te["date"].min()).days / 365.25, 1e-9)
    res = {
        "station": a.station, "horizon_days": H, "danger_level_m3s": thr,
        "future_rain_assumed": a.future_rain, "alert_prob_threshold": pt,
        "test_period": f"{te['date'].min().date()} to {te['date'].max().date()}",
        "model_day_level": scores(te["label"], te["warn"].astype(int), te["prob"]),
        "baseline_day_level": scores(te["label"], te["warn_base"].astype(int)),
        "model_false_alarm_days_per_year": float(((te["warn"]) & (te["label"] == 0)).sum() / years),
        "baseline_false_alarm_days_per_year": float(((te["warn_base"]) & (te["label"] == 0)).sum() / years),
        "persistence_cutoff_x_danger": q_cut,
        "persistence_day_level": scores(te["label"], te["warn_persist"].astype(int)),
        "persistence_false_alarm_days_per_year": float(((te["warn_persist"]) & (te["label"] == 0)).sum() / years),
    }
    ev_m = event_eval(raw, te, "warn", H, thr, pd.Timestamp(VAL_END))
    ev_b = event_eval(raw, te, "warn_base", H, thr, pd.Timestamp(VAL_END))
    ev_p = event_eval(raw, te, "warn_persist", H, thr, pd.Timestamp(VAL_END))
    for name, ev in (("model", ev_m), ("baseline", ev_b), ("persistence", ev_p)):
        hits = [e for e in ev if e["warned"]]
        firsts = [e for e in ev if e["first_of_season"]]
        res[f"{name}_events"] = {"total": len(ev), "warned": len(hits),
                                 "first_of_season_total": len(firsts),
                                 "first_of_season_warned": sum(e["warned"] for e in firsts),
                                 "median_lead_days": float(np.median([e["lead_days"] for e in hits])) if hits else 0.0}
    res["events_detail"] = ev_m

    out = OUT_DIR
    os.makedirs(out, exist_ok=True)
    tag = a.station + ("_futurerain" if a.future_rain else "")
    with open(os.path.join(out, f"metrics_{tag}.json"), "w") as f:
        json.dump(res, f, indent=2)
    joblib.dump({"model": m, "features": F, "danger_level": thr, "prob_threshold": pt,
                 "horizon": H, "future_rain": a.future_rain, "station": a.station},
                os.path.join(out, f"model_{tag}.joblib"))

    # Plot the test year with the biggest flood.
    s = raw.set_index("date")["discharge"]
    s_test = s[s.index > pd.Timestamp(VAL_END)]
    yr = s_test.idxmax().year
    sy = s.loc[str(yr)]
    w = te[(te["date"].dt.year == yr) & te["warn"]]
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(sy.index, sy.values, lw=1, label="discharge")
    ax.axhline(thr, color="r", ls="--", lw=1, label="danger level")
    ax.scatter(w["date"], w["q"], color="orange", s=12, zorder=3, label=f"model warning ({H}-day)")
    name = STATIONS.get(a.station, {}).get("name", a.station)
    ax.set_title(f"{name}, {yr} (held-out test year)")
    ax.set_ylabel("m3/s")
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(os.path.join(out, f"plot_{tag}.png"), dpi=120)

    print(json.dumps({k: v for k, v in res.items() if k != "events_detail"}, indent=2))
    print(f"Saved {out}: metrics_{tag}.json, model_{tag}.joblib, plot_{tag}.png")


if __name__ == "__main__":
    main()
