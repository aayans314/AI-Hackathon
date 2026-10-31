"""Starts the real server (temp folders, no Claude) and calls every endpoint like the browser does."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, json, tempfile, threading, urllib.request, urllib.error
import numpy as np, pandas as pd
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, ".."); sys.path.insert(0, root)
OUT = _testenv.OUT
data_dir = tempfile.mkdtemp(); os.makedirs(os.path.join(data_dir, "lakes", "imja"))
os.environ["SAJAG_DATA"] = data_dir
os.environ.pop("SAJAG_LAKES", None)
os.environ.pop("ANTHROPIC_API_KEY", None)

open(os.path.join(OUT, "model_trishuli_betrawati.joblib"), "w").write("x")
json.dump({"date": "2026-10-30", "discharge_m3s": 108.7, "danger_level_m3s": 598.7, "horizon_days": 3, "rain_last_3d_mm": 35.0,
           "rain_last_7d_mm": 35.4, "change_1d_pct_of_danger": 0.0, "status": "NORMAL", "probability": 0.0,
           "alert_threshold": 0.05, "warn": False, "station": "Trishuli @ Betrawati"},
          open(os.path.join(OUT, "prediction_trishuli_betrawati.json"), "w"))
ev = {"total": 30, "warned": 25, "first_of_season_total": 9, "first_of_season_warned": 7, "median_lead_days": 2.0}
json.dump({"test_period": "2017-01-01 to 2026-10-24", "model_events": ev, "baseline_events": dict(ev, warned=11),
           "persistence_events": dict(ev, warned=26), "model_false_alarm_days_per_year": 11.7,
           "baseline_false_alarm_days_per_year": 11.6, "persistence_false_alarm_days_per_year": 14.5},
          open(os.path.join(OUT, "metrics_trishuli_betrawati.json"), "w"))
d = pd.date_range("2026-07-03", periods=120)
pd.DataFrame({"date": d, "discharge": 100 + 450 * np.exp(-((np.arange(120) - 40) / 25.0) ** 2), "rain_mm": 1.0}).to_csv(
    os.path.join(data_dir, "trishuli_betrawati.csv"), index=False)
scenes = [{"lake": "imja", "date": dt, "area_km2": a, "area_range_km2": [a - .1, a + .1], "auto_flags": f, "human": None, "used": True}
          for dt, a, f in (("2019-10-05", 1.186, []), ("2021-10-04", 1.302, ["snow touching lake"]), ("2023-10-09", 1.687, []))]
json.dump({"ranking": [{"lake": "imja", "first": "2019-10-05", "last": "2023-10-09", "area_first_km2": 1.186, "area_last_km2": 1.687,
                        "trend_pct_per_year": 10.3, "scenes_used": ["2019-10-05", "2023-10-09"], "human_reviewed": False}],
           "scenes": scenes}, open(os.path.join(OUT, "lakes_summary.json"), "w"))

import server
srv = server.make_server(8700)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{port}"


def get(path, raw=False):
    with urllib.request.urlopen(B + path) as r:
        body = r.read()
        return (r.status, r.headers.get("Content-Type"), body) if raw else json.loads(body)


def post(path, body, expect=200):
    req = urllib.request.Request(B + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            assert r.status == expect, r.status
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        assert e.code == expect, (path, e.code, e.read())
        return json.loads(e.read() or b"{}")


st = get("/api/state")
assert st["forecast"]["prediction"]["status"] == "NORMAL" and len(st["forecast"]["history"]) == 120
assert st["forecast"]["skill"]["persistence"]["warned"] == 26 and st["lakes"][0]["lake"] == "imja"
assert st["surge"]["rows"][3]["place"] == "Betrawati" and st["surge"]["silent"]["alarm"] and st["has_key"] is False
print("state OK")
s, ct, body = get("/", raw=True); assert s == 200 and "text/html" in ct and b"app.js" in body
s, ct, body = get("/app.js", raw=True); assert "javascript" in ct and b"renderPredict" in body
s, ct, body = get("/style.css", raw=True); assert "text/css" in ct
for bad in ("/../config.py", "/%2e%2e/config.py", "/out/../config.py", "/out/x.py"):
    try:
        get(bad, raw=True); raise AssertionError("served " + bad)
    except urllib.error.HTTPError as e:
        assert e.code == 404, (bad, e.code)
print("static files OK, path traversal blocked OK")

sg = get("/api/surge?at=Betrawati&time=09:20&sat=18")
assert sg["rows"][0]["place"] == "Betrawati" and sg["rows"][-1]["warning_if_satellite_min"] == 360 + 18 * 60
try:
    get("/api/surge?time=8h40"); raise AssertionError("bad time accepted")
except urllib.error.HTTPError as e:
    assert e.code == 400 and "08:40" in json.loads(e.read())["error"]
print("surge OK")

tri = post("/api/triage", {"use_claude": False})
assert tri["n"] == 18 and len(tri["action"]) == 7 and tri["source"] == "saved answers"
assert post("/api/triage", {"use_claude": False, "text": "new post nobody has seen"}, 400)["error"].startswith("Turn on Claude")
assert "name" in post("/api/dispatch", {"by": "", "posts": ["p01"]}, 400)["error"]
dj = post("/api/dispatch", {"by": "Tester", "place": "Shankhamul", "need": "rescue", "posts": tri["action"][0]["posts"]})
assert dj["dispatched"] == [tri["action"][0]["posts"]] and get("/api/state")["triage"]["n"] == 18
print("triage, saved answers, new posts need Claude, dispatch needs a name OK")

dr = post("/api/alert/draft", {"source": "surge", "use_claude": False})
assert dr["draft"]["_source"] == "template" and dr["flags"] == [] and dr["nepali_warnings"] == []
ck = post("/api/alert/check", {"english": "call 1149", "nepali": "बाढ़", "facts": dr["facts"]})
assert ck["flags"] == ["1149"] and ck["nepali_warnings"]
assert "name" in post("/api/alert/decide", {"decision": "approve", "by": "", "draft": dr["draft"], "facts": dr["facts"]}, 400)["error"]
assert "reason" in post("/api/alert/decide", {"decision": "reject", "by": "T", "draft": dr["draft"], "facts": dr["facts"]}, 400)["error"]
ok = post("/api/alert/decide", {"decision": "approve", "by": "Tester", "english": "edited text", "nepali": dr["draft"]["nepali"],
                                "draft": dr["draft"], "facts": dr["facts"]})
assert ok["alerts"][0]["decision"] == "approve" and ok["alerts"][0]["edited"] and ok["alerts"][0]["by"] == "Tester"
post("/api/alert/decide", {"decision": "reject", "by": "Tester", "reason": "wrong", "draft": dr["draft"], "facts": dr["facts"]})
assert get("/api/state")["alerts"][0]["decision"] == "reject"
nd = post("/api/alert/draft", {"source": "forecast", "station": "trishuli_betrawati", "use_claude": True})
assert nd["note"] and "No API key" in nd["note"]
print("alert draft, live checks, approve (edited), reject needs reason, no-key note OK")

assert "Unknown lake" in post("/api/lakes/review", {"by": "T", "lake": "../../etc", "dates": ["x"], "decision": "accept"}, 400)["error"]
assert "Pick a year" in post("/api/lakes/review", {"by": "T", "lake": "imja", "dates": [], "decision": "accept"}, 400)["error"]
lr = post("/api/lakes/review", {"by": "Tester", "lake": "imja", "dates": ["2023-10-09"], "decision": "accept"})
rv = json.load(open(os.path.join(data_dir, "lakes", "imja", "review.json"), encoding="utf-8"))
assert rv["2023-10-09"]["by"] == "Tester" and "lakes" in lr
print("lake review OK (path traversal blocked)")
assert post("/api/nope", {}, 404)
srv.shutdown()
print("SERVER TESTS PASSED")
