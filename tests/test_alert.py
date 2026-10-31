"""Offline tests for draft_alert: templates, number check, Claude path, log."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401  (temp output folder)
import os, sys, json, subprocess
from types import SimpleNamespace as NS
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, "..")
sys.path.insert(0, root)
import draft_alert as da
out = _testenv.OUT
log = os.path.join(out, "alert_log.jsonl")
if os.path.exists(log): os.remove(log)

subprocess.run([sys.executable, os.path.join(root, "surge_eta.py")], cwd=root, check=True, capture_output=True)
json.dump({"date": "2026-10-30", "discharge_m3s": 640.0, "danger_level_m3s": 598.7, "horizon_days": 3,
           "rain_last_3d_mm": 80.0, "rain_last_7d_mm": 120.0, "change_1d_pct_of_danger": 5.0, "status": "WARN",
           "probability": 0.62, "alert_threshold": 0.05, "warn": True, "station": "Trishuli @ Betrawati"},
          open(os.path.join(out, "prediction_trishuli_betrawati.json"), "w"))
json.dump({"threshold": 0.0, "ranking": [{"lake": "imja", "scenes": 4, "first": "2019-10-12", "last": "2025-10-10",
           "area_first_km2": 1.21, "area_last_km2": 1.42, "change_pct": 17.4, "trend_km2_per_year": 0.035,
           "trend_pct_per_year": 2.9}], "scenes": []}, open(os.path.join(out, "lakes_summary.json"), "w"))

def run(*args):
    r = subprocess.run([sys.executable, os.path.join(root, "draft_alert.py"), *args, "--mock", "--decision", "approve",
                        "--reviewer", "test"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr; return r.stdout
for src in ("surge", "forecast", "lake"):
    o = run("--source", src)
    assert "Numbers not found in source data: none" in o, (src, o)     # templates never invent numbers
    assert "NE:" in o and "APPROVE" in o
print("templates OK")

entries = [json.loads(l) for l in open(log, encoding="utf-8")]
assert len(entries) == 3 and all(e["sent"] is False and e["decision"] == "approve" for e in entries)
print("log OK")

f = da.facts_surge()
bad = {"english": "Flood at Betrawati 09:20. Call 1149 now.", "nepali": "बेत्रावती ०९:२० मा, ५०० घर जोखिममा"}
flags = da.unverified_numbers(bad, f)
assert flags == ["1149", "500"], flags                                  # invented numbers caught (incl. Nepali digits)
print("number check OK")

class FakeMsgs:
    def create(self, **kw):
        from config import TASKS
        assert kw["model"] == TASKS["alert"]["model"] and "temperature" not in kw
        assert kw["output_config"] == {"effort": TASKS["alert"]["effort"]}
        return NS(content=[NS(type="thinking", thinking="."), NS(type="tool_use", name="write_alert",
                  input={"severity": "evacuate", "audience": "x", "english": "Betrawati ~09:20",
                         "nepali": "बेत्रावती ~09:20", "uncertainty": "est."})])
d = da.claude_draft(f, client=NS(messages=FakeMsgs()))
assert d["severity"] == "evacuate" and da.unverified_numbers(d, f) == []
print("claude path OK")

e = da.review(da.template_draft(f), f, [], decision="reject", reviewer="t", edits={"reason": "test"})
assert e["decision"] == "reject" and e["reason"] == "test"
e = da.review(da.template_draft(f), f, [], decision="edit", reviewer="t", edits={"english": "edited", "nepali": ""})
assert e["decision"] == "approve" and e["final"]["english"] == "edited" and e["final"]["nepali"] == e["ai_draft"]["nepali"]
import builtins
answers = iter(["r", "Tester", "wrong place"])
_inp = builtins.input; builtins.input = lambda prompt="": next(answers)
e = da.review(da.template_draft(f), f, [])
builtins.input = _inp
assert e["decision"] == "reject" and e["reviewer"] == "Tester", e["reviewer"]
answers = iter(["", "x", "a", "", "Tester"])                     # Enter alone and junk are asked again
builtins.input = lambda prompt="": next(answers)
e = da.review(da.template_draft(f), f, [])
builtins.input = _inp
assert e["decision"] == "approve" and e["reviewer"] == "Tester", (e["decision"], e["reviewer"])
print("review paths OK (no silent default, name required)")
w = da.nepali_warnings("बाढ़ चेतावनी - भोटेकोसी। नदी नपार गर्नुहोस् वा नपसनुहोस्।")
assert any("बाढी" in x for x in w) and any("कोशी" in x for x in w) and any("पार नगर्नुहोस्" in x for x in w), w
assert da.nepali_warnings(da.template_draft(f)["nepali"]) == []
ff = da.facts_surge(); assert ff["river_ne"] == "भोटेकोशी-त्रिशूली" and all("place_ne" in x for x in ff["expected"])
print("Nepali check + Nepali names in facts OK")
for n in ("alert_log.jsonl", "prediction_trishuli_betrawati.json", "lakes_summary.json", "surge_eta.json"):
    p = os.path.join(out, n)
    if os.path.exists(p): os.remove(p)
print("ALERT TESTS PASSED")
