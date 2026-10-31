"""Runs app.py against a stand-in Streamlit and simulates a reviewer's session (no real browser)."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, json, runpy, tempfile
import numpy as np, pandas as pd
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, ".."); sys.path.insert(0, root)
OUT = _testenv.OUT
data_dir = tempfile.mkdtemp(); os.makedirs(os.path.join(data_dir, "lakes", "testlake"))
os.environ["SAJAG_DATA"] = data_dir
os.environ.pop("SAJAG_LAKES", None)
os.environ.pop("ANTHROPIC_API_KEY", None)
NAME = "Your name"


class FakeST:
    def __init__(self):
        self.session_state, self.calls, self.over, self.clicks = {}, [], {}, set()
        self.sidebar = self
    def _rec(self, kind, *a, **k): self.calls.append((kind, (a[0] if a else None, k.get("text")))); return None
    def __getattr__(self, name):           # header, markdown, progress, line_chart, divider, ...
        return lambda *a, **k: self._rec(name, *a, **k)
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def tabs(self, labels): return [self for _ in labels]
    def columns(self, spec): return [self for _ in range(spec if isinstance(spec, int) else len(spec))]
    def expander(self, *a, **k): return self
    def container(self, *a, **k): return self
    def spinner(self, *a, **k): return self
    def text_input(self, label, value="", key=None, **k): return self.over.get(key or label, value)
    def text_area(self, label, value="", key=None, **k): return self.over.get(key or label, value)
    def checkbox(self, label, value=False, key=None, **k): return self.over.get(key or label, value)
    def number_input(self, label, min_value=None, max_value=None, value=0.0, step=None, **k): return self.over.get(label, value)
    def multiselect(self, label, options, key=None, **k): return self.over.get(key or label, [])
    def file_uploader(self, *a, **k): return None
    def selectbox(self, label, options, index=0, format_func=None, key=None, **k):
        options = list(options)
        if format_func: [format_func(o) for o in options]
        return self.over.get(key or label, options[index])
    def button(self, label, key=None, **k): return (key or label) in self.clicks


st = FakeST(); sys.modules["streamlit"] = st
def run(clicks=(), **over):
    st.clicks, st.over, st.calls = set(clicks), dict(over), []
    runpy.run_path(os.path.join(root, "app.py"), run_name="__main__")
    return list(st.calls)
def said(calls, kind, text): return any(k == kind and text in str(v) for k, v in calls)
def log(name): return [json.loads(l) for l in open(os.path.join(OUT, name), encoding="utf-8")]

open(os.path.join(OUT, "model_trishuli_betrawati.joblib"), "w").write("x")
json.dump({"date": "2026-10-30", "discharge_m3s": 108.7, "danger_level_m3s": 598.7, "horizon_days": 3,
           "rain_last_3d_mm": 35.0, "rain_last_7d_mm": 35.4, "change_1d_pct_of_danger": 0.0, "status": "NORMAL",
           "probability": 0.0, "alert_threshold": 0.05, "warn": False, "station": "Trishuli @ Betrawati"},
          open(os.path.join(OUT, "prediction_trishuli_betrawati.json"), "w"))
ev = {"total": 30, "warned": 25, "first_of_season_total": 9, "first_of_season_warned": 7, "median_lead_days": 2.0}
json.dump({"test_period": "2017-01-01 to 2026-10-24", "model_events": ev, "baseline_events": ev,
           "persistence_events": dict(ev, warned=26), "model_false_alarm_days_per_year": 11.7,
           "baseline_false_alarm_days_per_year": 11.6, "persistence_false_alarm_days_per_year": 14.5},
          open(os.path.join(OUT, "metrics_trishuli_betrawati.json"), "w"))
d = pd.date_range("2026-06-01", periods=150)
pd.DataFrame({"date": d, "discharge": np.linspace(100, 600, 150), "rain_mm": 1.0}).to_csv(
    os.path.join(data_dir, "trishuli_betrawati.csv"), index=False)


def write_lakes_fixture():
    json.dump({"ranking": [{"lake": "testlake", "trend_pct_per_year": 3.0, "first": "2023-10-09", "last": "2026-10-03",
                            "area_first_km2": 1.69, "area_last_km2": 1.84, "scenes_used": ["2023-10-09", "2026-10-03"],
                            "human_reviewed": False, "change_beyond_uncertainty": False}],
               "scenes": [{"lake": "testlake", "date": dt, "area_km2": a, "area_range_km2": [a - .1, a + .1],
                           "auto_flags": [], "human": None, "used": True} for dt, a in (("2023-10-09", 1.69), ("2026-10-03", 1.84))]},
              open(os.path.join(OUT, "lakes_summary.json"), "w"))


write_lakes_fixture()
c = run()
assert said(c, "markdown", "🟢 Normal") and said(c, "metric", "Chance of flooding") and said(c, "line_chart", "")
assert said(c, "markdown", "not checked by a person yet") and said(c, "progress", "") and said(c, "error", "silent")
assert said(c, "write", "25 of 30") and said(c, "write", "26 of 30")
print("render: status, chart, lake line, surge bars, honest comparison OK")

c = run(clicks={"Write draft", "Read posts"}, **{NAME: "Tester"})
assert st.session_state["alert"]["draft"]["_source"] == "template" and st.session_state["triage"]["n"] == 18
assert said(c, "success", "Every number") and said(c, "markdown", "Shankhamul") and said(c, "markdown", "Check these")
assert said(c, "markdown", "\\~08:42"), "tildes must be escaped in the message preview"
print("draft + triage cards + escaping OK")

q = st.session_state["triage"]["q"]; first = "sent_" + "_".join(q["action_queue"][0]["post_ids"])
c = run(**{NAME: "Tester", first: True}); c = run(**{NAME: "Tester", first: True})   # rerun must not double-log
dl = log("dispatch_log.jsonl"); assert len(dl) == 1 and dl[0]["by"] == "Tester" and dl[0]["place"] == q["action_queue"][0]["location"]
print("team sent -> dispatch log (once) OK")

c = run(clicks={"ok_1"}, **{NAME: "Tester"}); assert log("alert_log.jsonl")[-1]["decision"] == "approve"
c = run(clicks={"ok_1"}, en_1="Evacuate now, call 1149", **{NAME: "Tester"})
assert said(c, "warning", "1149") and log("alert_log.jsonl")[-1]["final"]["english"] == "Evacuate now, call 1149"
c = run(ne_1="बाढ़ आउँदैछ", **{NAME: "Tester"}); assert said(c, "warning", "Check the Nepali")
c = run(clicks={"no_1"}, **{NAME: "Tester"}); assert said(c, "warning", "reason")
c = run(clicks={"no_1"}, why_1="wrong place", **{NAME: "Tester"}); assert log("alert_log.jsonl")[-1]["reason"] == "wrong place"
c = run(clicks={"ok_1"}, **{NAME: ""}); assert said(c, "warning", "name")
print("approve / edit with flagged number / reject needs reason / no-name blocked OK")

c = run(clicks={"acc_testlake"}, pick_testlake=["2023-10-09"], **{NAME: "Tester"})
rv = json.load(open(os.path.join(data_dir, "lakes", "testlake", "review.json"), encoding="utf-8"))
assert rv["2023-10-09"]["decision"] == "accept" and rv["2023-10-09"]["by"] == "Tester"
write_lakes_fixture()
c = run(clicks={"acc_testlake"}, **{NAME: "Tester"}); assert said(c, "warning", "Pick a year")
print("lake keep/drop OK")

c = run(clicks={"Write draft"}, **{"About": "forecast"}); assert said(c, "markdown", "Advisory")
c = run(**{"Time": "8h40"}); assert said(c, "error", "08:40")
c = run(**{"Seen from space, hours earlier": 18.0}); assert said(c, "progress", "if seen from space")
os.remove(os.path.join(OUT, "lakes_summary.json")); c = run(); assert said(c, "info", "No lake data yet")
print("forecast draft, bad time, satellite what-if, empty state OK")
print("APP TESTS PASSED")