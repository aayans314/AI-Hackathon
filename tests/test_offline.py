"""Offline tests: fetch parsing (mocked HTTP), merge, live assess()."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401  (temp output folder)
import os, sys, json
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pandas as pd, numpy as np, joblib
import fetch_data, predict_now

class FakeResp:
    def __init__(self, payload, code=200): self.p, self.status_code, self.text = payload, code, json.dumps(payload)
    def json(self): return self.p

calls = []
def fake_get(url, params=None, timeout=None):
    calls.append((url, dict(params)))
    days = pd.date_range("2024-07-01", "2024-07-05").strftime("%Y-%m-%d").tolist()
    if "flood" in url:
        return FakeResp({"daily": {"time": days, "river_discharge": [100, 120, None, 180, 200]}})
    if "archive" in url or "forecast" in url:
        v = 10.0 if params["latitude"] == 27.97 else 20.0   # centre 10, neighbours 20
        return FakeResp({"daily": {"time": days, "precipitation_sum": [v, v, v, None, v]}})
    return FakeResp({"error": True, "reason": "bad"}, 400)

fetch_data.requests.get = fake_get
q = fetch_data.fetch_discharge(27.97, 85.19, "2024-07-01", "2024-07-05")
assert q["discharge"].isna().sum() == 1 and len(q) == 5, q
r = fetch_data.rain_box(27.97, 85.19, fetch_data.fetch_rain_archive, "2024-07-01", "2024-07-05")
assert abs(r["rain_mm"].iloc[0] - 14.0) < 1e-9, r   # 3 pts share lat 27.97 (10), 2 differ (20)
assert pd.isna(r["rain_mm"].iloc[3]), r   # all-NaN day stays NaN
assert len([c for c in calls if "archive" in c[0]]) == 5
p = calls[-1][1]; assert p["daily"] == "precipitation_sum" and p["timezone"] == "Asia/Kathmandu"
m = fetch_data.merge_daily(q.drop(index=2), r)               # gap day must reappear as NaN
assert len(m) == 5 and pd.isna(m.loc[2, "discharge"]), m
try:
    fetch_data.get_json("https://bad.example", {}); raise AssertionError("should fail")
except RuntimeError as e:
    assert "bad" in str(e)
print("fetch/merge tests OK")

# assess(): use synthetic series + trained model; pick a day below and a day above danger
import subprocess
_root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if not os.path.exists(os.path.join(_testenv.OUT, "model__synthetic_test.joblib")):   # standalone run
    subprocess.run([sys.executable, os.path.join(_root, "tests", "make_synthetic_series.py")], check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(_root, "train_forecast.py"), "--station", "_synthetic_test"],
                   check=True, capture_output=True)
df = pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "data", "_synthetic_test.csv"), parse_dates=["date"])
b = joblib.load(os.path.join(_testenv.OUT, "model__synthetic_test.joblib"))
thr = b["danger_level"]
below = df[(df.date.dt.year == 2022) & (df.discharge < thr * 0.9)].date.iloc[200].date()
above = df[(df.discharge > thr * 1.05) & (df.date.dt.year >= 2018)].date.iloc[0].date()
for d in (below, above):
    window = df[(df.date >= pd.Timestamp(d) - pd.Timedelta(days=60)) & (df.date <= pd.Timestamp(d) + pd.Timedelta(days=4))].copy()
    window.loc[window.date > pd.Timestamp(d), "discharge"] = np.nan   # future discharge unknown live
    res = predict_now.assess(window, b, d)
    print(d, res["status"], res.get("probability"))
    assert res["status"] in ("NORMAL", "WARN", "ABOVE_DANGER_NOW")
print("assess tests OK")
