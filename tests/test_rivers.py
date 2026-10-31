"""add_rivers.py offline: picks the wettest grid cell, skips weak points, saves the point; config applies it."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, json, tempfile, subprocess
import pandas as pd
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, ".."); sys.path.insert(0, root)
data_dir = tempfile.mkdtemp(); os.environ["SAJAG_DATA"] = data_dir
import config, add_rivers
add_rivers.POINTS = os.path.join(data_dir, "station_points.json")

def fake(lat, lon, start, end):          # the main river sits at (+0.05 lat, -0.05 lon) of the default point
    base = config.STATIONS["koshi_chatara"]
    big = abs(lat - (base["lat"] + 0.05)) < 1e-6 and abs(lon - (base["lon"] - 0.05)) < 1e-6
    return pd.DataFrame({"date": pd.date_range(start, periods=3), "discharge": [1500.0 if big else 40.0] * 3})
add_rivers.fetch_discharge = fake
(q, lat, lon), grid = add_rivers.probe_best("koshi_chatara")
assert q == 1500 and len(grid) == 9 and abs(lat - (config.STATIONS["koshi_chatara"]["lat"] + 0.05)) < 1e-9, (q, lat, lon)
add_rivers.save_point("koshi_chatara", lat, lon)
saved = json.load(open(add_rivers.POINTS)); assert saved["koshi_chatara"] == {"lat": lat, "lon": lon}
print("probe picks the main river, point saved OK")

env = dict(os.environ, SAJAG_DATA=data_dir)
r = subprocess.run([sys.executable, "-c", "import config; s=config.STATIONS['koshi_chatara']; print(s['lat'], s['lon'])"],
                   cwd=root, env=env, capture_output=True, text=True)
assert r.stdout.split() == [str(lat), str(lon)], (r.stdout, r.stderr)
print("config uses the saved point OK")
print("RIVERS TESTS PASSED")
