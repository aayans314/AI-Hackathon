"""get_map.py offline: border simplified, rivers clipped to the map frame and named, river matching."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401
import os, sys, re, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import get_map as gm

square = [[80 + i * 0.001, 27.0] for i in range(1000)] + [[81, 28], [80, 28], [80, 27.0]]   # many points on a straight edge
border = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
          "geometry": {"type": "Polygon", "coordinates": [square]}}]}
rivers = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"name": "Karnali"}, "geometry": {"type": "LineString",
        "coordinates": [[81.3, 30.2], [81.5, 29.5], [81.3, 28.6], [81.1, 27.5]]}},
    {"type": "Feature", "properties": {"name_en": "Sun Kosi", "name": "x"}, "geometry": {"type": "MultiLineString",
        "coordinates": [[[85.9, 27.9], [86.5, 27.2]], [[90.0, 25.0], [91.0, 25.5]]]}},          # second piece is outside the frame
    {"type": "Feature", "properties": {"name": "Ganges"}, "geometry": {"type": "LineString",
        "coordinates": [[83.0, 25.0], [84.0, 26.5], [85.0, 26.6], [86.0, 25.0]]}},               # dips in and out of the frame
    {"type": "Feature", "properties": None, "geometry": None}]}
d = gm.build(border, rivers)
ring = d["border"][0]
assert len(d["border"]) == 1 and 4 <= len(ring) <= 6, ring                                  # straight edge collapsed...
assert [81, 28] in ring and [80, 28] in ring and ring[0] == ring[-1], ring                  # ...but corners and closure kept
names = [r["name"] for r in d["rivers"]]
assert names.count("Karnali") == 1 and names.count("Sun Kosi") == 1 and names.count("Ganges") == 1, names
g = next(r for r in d["rivers"] if r["name"] == "Ganges")["coords"]
assert all(gm.inside(p) for p in g) and len(g) == 2, g
assert all(gm.inside(p) for r in d["rivers"] for p in r["coords"])
assert json.loads(json.dumps(d))["sources"]["rivers"].startswith("Natural Earth")
print("border simplified, rivers clipped to the map and named OK")

hits = {rid: [n for n in ("Karnali", "Sun Kosi", "Arun", "Bagmati", "Kali Gandaki", "Trishuli", "Ganges") if re.search(p, n, re.I)]
        for rid, p in gm.MATCH.items()}
assert hits == {"bhotekoshi_trishuli": ["Trishuli"], "bagmati": ["Bagmati"], "narayani": ["Kali Gandaki"],
                "koshi": ["Sun Kosi", "Arun"], "karnali": ["Karnali"]}, hits
js = open(os.path.join(os.path.dirname(gm.__file__), "web", "app.js"), encoding="utf-8").read()
for rid, p in gm.MATCH.items():                                    # app and script must agree on the patterns
    assert f"{rid}: /{p}/i" in js, (rid, p)
print("river matching (same in the app) OK")
print("MAP TESTS PASSED")
