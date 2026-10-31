"""Starts the real server (temp folders, no Claude) and walks through the demo like the browser does."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, json, time, tempfile, threading, urllib.request, urllib.error
import numpy as np, pandas as pd
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, ".."); sys.path.insert(0, root)
OUT = _testenv.OUT
data_dir = tempfile.mkdtemp(); os.environ["SAJAG_DATA"] = data_dir
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ["SAJAG_ADMIN_PASSCODE"] = "test-pass"

open(os.path.join(OUT, "model_trishuli_betrawati.joblib"), "w").write("x")
json.dump({"date": "2026-10-30", "discharge_m3s": 108.7, "danger_level_m3s": 598.7, "horizon_days": 3, "rain_last_3d_mm": 35.0,
           "rain_last_7d_mm": 35.4, "change_1d_pct_of_danger": 0.0, "status": "NORMAL", "probability": 0.0,
           "alert_threshold": 0.05, "warn": False, "station": "Trishuli @ Betrawati"},
          open(os.path.join(OUT, "prediction_trishuli_betrawati.json"), "w"))
json.dump({"test_period": "2017-01-01 to 2026-10-24", "model_events": {"total": 30, "warned": 25}},
          open(os.path.join(OUT, "metrics_trishuli_betrawati.json"), "w"))
pd.DataFrame({"date": pd.date_range("2026-07-03", periods=120), "discharge": np.linspace(500, 110, 120), "rain_mm": 1.0}).to_csv(
    os.path.join(data_dir, "trishuli_betrawati.csv"), index=False)
os.makedirs(os.path.join(OUT, "lakes"), exist_ok=True)
for d in ("2023-10-09", "2026-10-03", "2019-10-05"):
    open(os.path.join(OUT, "lakes", f"imja_{d}.png"), "wb").write(b"\x89PNG\r\n\x1a\n")
scenes = [{"lake": "imja", "date": d, "area_km2": a, "auto_flags": f, "human": h, "used": u, "image": f"lakes/imja_{d}.png"}
          for d, a, f, h, u in (("2019-10-05", 1.19, [], {"decision": "reject", "by": "T", "reason": "east end cut off"}, False),
                                ("2023-10-09", 1.69, [], {"decision": "accept", "by": "T", "reason": "ok"}, True),
                                ("2026-10-03", 1.84, ["far"], {"decision": "accept", "by": "T", "reason": "ok"}, True))]
json.dump({"ranking": [{"lake": "imja", "first": "2023-10-09", "last": "2026-10-03", "area_first_km2": 1.69, "area_last_km2": 1.84,
                        "trend_pct_per_year": 3.0, "human_reviewed": True}], "scenes": scenes},
          open(os.path.join(OUT, "lakes_summary.json"), "w"))

# a second river with a model -> it becomes clickable with its own status
open(os.path.join(OUT, "model_koshi_chatara.joblib"), "w").write("x")
json.dump({"date": "2026-10-30", "discharge_m3s": 2100.0, "danger_level_m3s": 4800.0, "horizon_days": 3, "status": "WARN",
           "probability": 0.31, "alert_threshold": 0.05, "warn": True, "station": "Koshi @ Chatara", "rain_last_3d_mm": 80.0,
           "rain_last_7d_mm": 90.0, "change_1d_pct_of_danger": 4.0}, open(os.path.join(OUT, "prediction_koshi_chatara.json"), "w"))
kd = pd.date_range("2016-01-01", "2026-10-30", freq="D")
kq = np.full(len(kd), 900.0)
for day, q in (("2017-08-13", 5200.0), ("2017-08-20", 5100.0), ("2019-07-12", 4300.0), ("2024-09-28", 6100.0)):
    kq[kd.get_loc(pd.Timestamp(day))] = q
pd.DataFrame({"date": kd, "discharge": kq, "rain_mm": 1.0}).to_csv(os.path.join(data_dir, "koshi_chatara.csv"), index=False)
import config; config.ADMIN_PASSCODE = "test-pass"
import server
server.ADMIN_PASSCODE = "test-pass"
srv = server.make_server(8700); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{port}"
TOKEN = None


def call(path, body=None, expect=200, token=True, raw=False):
    headers = {"Content-Type": "application/json"}
    if token and TOKEN:
        headers["X-Sajag-Token"] = TOKEN
    req = urllib.request.Request(B + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        with urllib.request.urlopen(req) as r:
            assert r.status == expect, (path, r.status)
            data = r.read()
            return (r.headers.get("Content-Type"), data) if raw else json.loads(data)
    except urllib.error.HTTPError as e:
        assert e.code == expect, (path, e.code, e.read())
        return json.loads(e.read() or b"{}")


# roles
assert "passcode" in call("/api/login", {"name": "Aayan", "passcode": "nope"}, 401)["error"].lower()
assert call("/api/admin/state", expect=401, token=False)["error"]
assert call("/api/sim/start", {}, 401, token=False)
TOKEN = call("/api/login", {"name": "Aayan", "passcode": "test-pass"})["token"]
st = call("/api/admin/state")
assert st["name"] == "Aayan" and st["forecast"]["prediction"]["status"] == "NORMAL" and st["forecast"]["caught"] == 25
assert [r["id"] for r in st["rivers"] if r["active"]] == ["bhotekoshi_trishuli", "koshi"] and not st["sim"]["running"]
assert {r["id"]: r["status"] for r in st["rivers"]} == {"bhotekoshi_trishuli": "normal", "bagmati": "nodata", "narayani": "nodata",
                                                        "koshi": "watch", "karnali": "nodata"}
assert st["forecasts"]["koshi"]["prediction"]["status"] == "WARN" and st["forecasts"]["koshi"]["name"] == "Koshi at Chatara"
pk = st["forecasts"]["koshi"]["peaks"]   # biggest flow of each year, top 5; 2017 counted once
assert [p["date"] for p in pk[:3]] == ["2024-09-28", "2017-08-13", "2019-07-12"] and pk[0]["q"] == 6100 and len(pk) == 5, pk
assert st["forecasts"]["koshi"]["years"] == [2016, 2026]
kr = next(r for r in st["rivers"] if r["id"] == "koshi"); assert kr["place"] == "Chatara" and kr["lat"] == config.STATIONS["koshi_chatara"]["lat"]
lake = st["lakes"][0]
assert [x["date"] for x in lake["featured"]] == ["2023-10-09", "2026-10-03"] and lake["featured"][0]["url"].startswith("/out/lakes/")
assert [x["date"] for x in lake["others"]] == ["2019-10-05"]
pub = call("/api/public/state", token=False)
assert {r["id"]: r["status"] for r in pub["rivers"]}["koshi"] == "watch" and "2100" not in json.dumps(pub)   # status, no numbers
assert pub["alert"] is None and pub["simulation"] is False and "spend" not in pub and "Aayan" not in json.dumps(pub)
print("logins, official-only data, featured satellite years, resident sees no alert OK")

ct, body = call("/out/lakes/imja_2023-10-09.png", raw=True); assert ct == "image/png"
for bad in ("/../config.py", "/out/../config.py", "/out/lakes/../../config.py", "/out/x.py"):
    try:
        urllib.request.urlopen(B + bad); raise AssertionError("served " + bad)
    except urllib.error.HTTPError as e:
        assert e.code == 404, (bad, e.code)
ct, body = call("/", raw=True); assert "text/html" in ct
print("static files, lake images, path traversal blocked OK")

rp = call("/api/replay", {"at": "Betrawati", "time": "09:20"}); assert rp["rows"][0]["place"] == "Betrawati"
assert "08:40" in call("/api/replay", {"time": "8h40"}, 400)["error"]
tri = call("/api/triage", {"use_claude": False})["triage"]; assert tri["n"] == 18 and len(tri["action"]) == 7
assert "No API key" in call("/api/triage", {"use_claude": True}, 400)["error"]
print("replay, example posts OK")

# the simulation: 1 simulated minute = 0.05 s
call("/api/sim/start", {"use_claude": False, "seconds_per_minute": 0.05})
assert "No surge" in call("/api/alert/draft", {"source": "surge"}, 400)["error"]          # before 08:40
time.sleep(1.2)                                                                          # past 08:40 + gauge silence
st = call("/api/admin/state"); s = st["sim"]
assert s["running"] and s["detected"] and s["gauge_silent"] and s["towns"][0]["status"] == "hit"
assert {r["id"]: r["status"] for r in st["rivers"]}["bhotekoshi_trishuli"] == "danger"
assert call("/api/public/state", token=False)["alert"] is None                           # no approval yet -> nothing public
deadline = time.time() + 10
while time.time() < deadline:
    st = call("/api/admin/state")
    if len(st["sim"]["feed"]) == 15 and not st["sim"]["parsing"] and st["triage"] and len(st["triage"]["action"]) == 7:
        break
    time.sleep(0.2)
s, t = st["sim"], st["triage"]
assert len(s["feed"]) == 15 and all(p["read"] for p in s["feed"]), s["feed"][:2]
assert len(t["action"]) == 7 and len(t["verify"]) == 1 and len(t["missing"]) == 1 and t["ignored"][0]["post"] == "s14"
assert {"t", "what"} <= set(s["events"][0]) and any("stopped reporting" in e["what"] for e in s["events"])
print("simulation: detection, silent gauge, 15 posts arrive and are read, 7 action items OK")

dr = call("/api/alert/draft", {"source": "surge", "use_claude": False})
assert dr["facts"]["detected_time"] == "08:40" and "Social media posts are not used" in dr["basis"] and not dr["flags"]
assert "reason" in call("/api/alert/decide", {"decision": "reject", "draft": dr["draft"], "facts": dr["facts"]}, 400)["error"]
ok = call("/api/alert/decide", {"decision": "approve", "draft": dr["draft"], "facts": dr["facts"],
                               "english": dr["draft"]["english"], "nepali": dr["draft"]["nepali"]})
assert ok["published"]["by"] == "Aayan" and ok["alerts"][0]["decision"] == "approve"
pub = call("/api/public/state", token=False)
assert pub["alert"]["nepali"] == dr["draft"]["nepali"] and pub["simulation"] and pub["towns"] and pub["front_km"] > 0
assert "by" not in pub["alert"]
print("approve and send -> residents see the alert, towns and flood front OK")

d = call("/api/dispatch", {"place": t["action"][0]["place"], "need": "rescue", "posts": t["action"][0]["posts"]})
assert d["dispatched"] == [t["action"][0]["posts"]]
call("/api/sim/start", {"use_claude": False, "seconds_per_minute": 0.05})           # a new run starts clean
st2 = call("/api/admin/state")
assert st2["dispatched"] == [] and st2["alerts"] == [] and st2["published"] is None, (st2["dispatched"], st2["alerts"])
call("/api/sim/reset", {})
tri2 = call("/api/triage", {"use_claude": False})["triage"]
call("/api/dispatch", {"place": tri2["action"][0]["place"], "need": "rescue", "posts": tri2["action"][0]["posts"]})
assert len(call("/api/admin/state")["dispatched"]) == 1
call("/api/triage", {"use_claude": False})                                           # reading the posts again starts clean
assert call("/api/admin/state")["dispatched"] == []
assert len(open(os.path.join(OUT, "dispatch_log.jsonl")).read().splitlines()) == 2    # but the audit log keeps both
print("team-sent marks reset with each run, decisions shown per run, audit log kept OK")
call("/api/sim/reset", {})
pub = call("/api/public/state", token=False); assert pub["alert"] is None and not pub["simulation"]
call("/api/logout", {}); assert call("/api/admin/state", expect=401)
srv.shutdown()
print("dispatch, reset clears the public alert, logout OK")
print("SERVER TESTS PASSED")