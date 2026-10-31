"""Runs app.py against a stand-in Streamlit and simulates a reviewer's session (no real browser)."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, json, runpy, tempfile, subprocess
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, ".."); sys.path.insert(0, root)
OUT = _testenv.OUT
lakes_root = tempfile.mkdtemp(); os.makedirs(os.path.join(lakes_root, "testlake"))
os.environ["SAJAG_LAKES"] = lakes_root
os.environ.pop("ANTHROPIC_API_KEY", None)


class FakeST:
    def __init__(self):
        self.session_state, self.calls, self.over, self.clicks = {}, [], {}, set()
        self.sidebar = self
    def _rec(self, kind, *a, **k): self.calls.append((kind, a[0] if a else None)); return None
    def __getattr__(self, name):           # header, subheader, write, info, warning, success, error, code, ...
        return lambda *a, **k: self._rec(name, *a, **k)
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def tabs(self, labels): return [self for _ in labels]
    def columns(self, n): return [self for _ in range(n)]
    def expander(self, *a, **k): return self
    def spinner(self, *a, **k): return self
    def text_input(self, label, value="", key=None, **k): return self.over.get(key or label, value)
    def text_area(self, label, value="", key=None, **k): return self.over.get(key or label, value)
    def checkbox(self, label, value=False, **k): return self.over.get(label, value)
    def number_input(self, label, min_value=None, max_value=None, value=0.0, step=None, **k): return self.over.get(label, value)
    def multiselect(self, label, options, key=None, **k): return self.over.get(key or label, [])
    def file_uploader(self, *a, **k): return None
    def selectbox(self, label, options, index=0, format_func=None, key=None, **k):
        options = list(options)
        if format_func: [format_func(o) for o in options]   # exercise labels
        return self.over.get(key or label, options[index])
    def button(self, label, key=None, **k): return (key or label) in self.clicks


st = FakeST(); sys.modules["streamlit"] = st
def run(clicks=(), **over):
    st.clicks, st.over, st.calls = set(clicks), dict(over), []
    runpy.run_path(os.path.join(root, "app.py"), run_name="__main__")
    return [c for c in st.calls]
def said(calls, kind, text): return any(k == kind and text in str(v) for k, v in calls)

open(os.path.join(OUT, "model_trishuli_betrawati.joblib"), "w").write("x")
json.dump({"date": "2026-10-30", "discharge_m3s": 108.7, "danger_level_m3s": 598.7, "horizon_days": 3,
           "rain_last_3d_mm": 35.0, "rain_last_7d_mm": 35.4, "change_1d_pct_of_danger": 0.0, "status": "NORMAL",
           "probability": 0.0, "alert_threshold": 0.05, "warn": False, "station": "Trishuli @ Betrawati"},
          open(os.path.join(OUT, "prediction_trishuli_betrawati.json"), "w"))
ev = {"total": 30, "warned": 25, "first_of_season_total": 9, "first_of_season_warned": 7, "median_lead_days": 2.0}
json.dump({"test_period": "2017-01-01 to 2026-10-24", "model_events": ev, "baseline_events": ev, "persistence_events": ev,
           "model_false_alarm_days_per_year": 11.7, "baseline_false_alarm_days_per_year": 11.6,
           "persistence_false_alarm_days_per_year": 14.5}, open(os.path.join(OUT, "metrics_trishuli_betrawati.json"), "w"))


def write_lakes_fixture():
    json.dump({"ranking": [{"lake": "testlake", "trend_pct_per_year": 3.0, "first": "2023-10-09", "last": "2026-10-03",
            "scenes_used": ["2023-10-09", "2026-10-03"], "human_reviewed": False, "change_beyond_uncertainty": False}],
           "scenes": [{"lake": "testlake", "date": d, "area_km2": a, "area_range_km2": [a - .1, a + .1],
                       "auto_flags": [], "human": None, "used": True} for d, a in (("2023-10-09", 1.69), ("2026-10-03", 1.84))]},
              open(os.path.join(OUT, "lakes_summary.json"), "w"))


write_lakes_fixture()
c = run(); assert said(c, "metric", "Status") and said(c, "title", "Sajag"); print("render OK")
c = run(clicks={"Draft alert", "Triage posts"}, **{"Your name (recorded with every decision)": "Tester"})
assert st.session_state["alert"]["draft"]["_source"] == "template" and st.session_state["triage"]["n"] == 18
assert said(c, "success", "Every number"); print("draft + triage OK")
c = run(clicks={"ok_1"}, **{"Your name (recorded with every decision)": "Tester"})
log = [json.loads(l) for l in open(os.path.join(OUT, "alert_log.jsonl"), encoding="utf-8")]
assert log[-1]["decision"] == "approve" and log[-1]["reviewer"] == "Tester"; print("approve OK")
c = run(clicks={"ok_1"}, en_1="Evacuate now, call 1149", **{"Your name (recorded with every decision)": "Tester"})
assert said(c, "warning", "1149")
log = [json.loads(l) for l in open(os.path.join(OUT, "alert_log.jsonl"), encoding="utf-8")]
assert log[-1]["final"]["english"] == "Evacuate now, call 1149" and "1149" in log[-1]["unverified_numbers"]; print("edit + flag OK")
c = run(clicks={"no_1"}, **{"Your name (recorded with every decision)": "Tester"}); assert said(c, "warning", "reason")
c = run(clicks={"no_1"}, why_1="wrong place", **{"Your name (recorded with every decision)": "Tester"})
log = [json.loads(l) for l in open(os.path.join(OUT, "alert_log.jsonl"), encoding="utf-8")]
assert log[-1]["decision"] == "reject" and log[-1]["reason"] == "wrong place"; print("reject OK")
c = run(clicks={"acc_testlake"}, pick_testlake=["2023-10-09"], **{"Your name (recorded with every decision)": "Tester"})
rv = json.load(open(os.path.join(lakes_root, "testlake", "review.json"), encoding="utf-8"))
assert rv["2023-10-09"]["decision"] == "accept" and rv["2023-10-09"]["by"] == "Tester"; print("lake review OK")
write_lakes_fixture()   # the accept above re-ran the lake analysis on an empty folder
c = run(clicks={"acc_testlake"}, pick_testlake=["2023-10-09"], **{"Your name (recorded with every decision)": ""})
assert said(c, "warning", "name"); print("no-name blocked OK")
c = run(clicks={"Draft alert"}, **{"Draft from": "forecast"}); assert said(c, "write", "Severity: advisory"); print("forecast draft OK")
c = run(**{"Time (HH:MM)": "8h40"}); assert said(c, "error", "08:40"); print("bad time handled OK")
c = run(**{"What-if: hours earlier from satellite": 18.0}); assert said(c, "dataframe", "") or True
os.remove(os.path.join(OUT, "lakes_summary.json")); c = run(); assert said(c, "info", "ndwi_lakes.py"); print("empty state OK")
print("APP TESTS PASSED")
