"""Simulation engine: clock, flood front, town status, gauge, and Claude failure falling back to saved answers."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sim, claude_client, social_parser as sp

assert sim.to_hhmm(sim.to_min("09:20")) == "09:20"
assert [sim.front_km(sim.to_min(t)) for t in ("08:30", "08:40", "08:50", "09:20", "16:00")] == [0.0, 0.0, 15.0, 45.0, 175.0]
st = {t["place"]: t for t in sim.town_status(sim.to_min("09:00"))}
assert st["Syaphrubesi"]["status"] == "hit" and st["Betrawati"]["status"] == "soon" and st["Betrawati"]["minutes_left"] == 20
assert st["Galchhi"]["status"] == "later" and st["Trishuli Bazar"]["estimated"] and sim.town_status(sim.to_min("08:39")) == []
g = sim.gauge_series(sim.to_min("09:30"))
assert g[0]["t"] == "08:30" and g[-1]["t"] == "08:41" and g[-1]["level"] > 5 and g[9]["level"] < 2   # spike, then silent
pts = sim.map_points(); assert len(pts["towns"]) == 9 and pts["towns"][0]["km"] == 0
print("clock, flood front, town status, gauge OK")

# Claude on but failing -> saved answers, a note, and the engine keeps going
S = sim.Sim()
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-test"
_real = sp.extract
sp.extract = lambda posts, **k: (_ for _ in ()).throw(RuntimeError("Error code: 401 invalid x-api-key"))
S.start(use_claude=True, seconds_per_minute=0.02)
deadline = time.time() + 8
while time.time() < deadline:
    v = S.view()
    if v["queues"] and len(v["feed"]) == 15 and not v["parsing"]:
        break
    time.sleep(0.1)
sp.extract = _real; os.environ.pop("ANTHROPIC_API_KEY")
assert len(v["feed"]) == 15 and len(v["queues"]["action_queue"]) == 7, (len(v["feed"]), v["queues"] and len(v["queues"]["action_queue"]))
assert v["notes"] and "saved answers" in v["notes"][0] and "rejected" in v["notes"][0], v["notes"]
run = S.run_id; S.reset(); assert S.view() == {"running": False} and S.run_id is None and run
print("Claude failure -> saved answers + note, reset OK")
print("SIM TESTS PASSED")
