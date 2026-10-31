"""Download a real map of Nepal for the app: the national border and the river network. Needs internet once.

  python get_map.py        -> writes web/map_data.json (small), then restart server.py

Border: world-countries package (github.com/mledoze/countries, ODbL licence).
Rivers: Natural Earth 1:10m river centerlines (public domain), clipped to Nepal's area and simplified.
If this is never run, the app falls back to an approximate outline and approximate river courses."""
import json
import os
import re
import sys
import time

import requests

from config import ROOT

BORDER_URL = "https://cdn.jsdelivr.net/npm/world-countries@5.1.0/data/npl.geo.json"
RIVERS_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
              "ne_10m_rivers_lake_centerlines.geojson")
BBOX = (79.8, 26.1, 88.5, 30.7)          # lon_min, lat_min, lon_max, lat_max (same frame as the app's map)
OUT = os.path.join(ROOT, "web", "map_data.json")
# Which river lines belong to which river in the app (by name in the data).
MATCH = {"bhotekoshi_trishuli": r"trishuli|trisuli", "bagmati": r"bagmati", "narayani": r"narayani|gandak",
         "koshi": r"kosi|koshi|arun|tamur", "karnali": r"karnali|ghaghara|humla"}


def get(url, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            if i == tries - 1:
                raise RuntimeError(f"couldn't download {url.split('/')[-1]}: {e}")
            print(f"  network problem ({type(e).__name__}), retrying in {3 * (i + 1)} s...")
            time.sleep(3 * (i + 1))


def simplify(pts, tol):
    """Douglas-Peucker (iterative). Keeps the shape, drops points closer than tol (degrees) to the line."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        norm = (dx * dx + dy * dy) ** 0.5
        best, idx = -1.0, None
        for i in range(a + 1, b):
            x, y = pts[i]
            if norm < 1e-12:   # closed ring (start == end): distance to the point, not to a line
                d = ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
            else:
                d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def inside(p, box=BBOX):
    return box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3]


def clip(line):
    """Pieces of a line that fall inside the map frame."""
    pieces, cur = [], []
    for p in line:
        if inside(p):
            cur.append(p)
        elif cur:
            pieces.append(cur)
            cur = []
    if cur:
        pieces.append(cur)
    return [c for c in pieces if len(c) >= 2]


def rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [poly[0] for poly in geom["coordinates"]]
    return []


def lines(geom):
    if not geom:
        return []
    if geom["type"] == "LineString":
        return [geom["coordinates"]]
    if geom["type"] == "MultiLineString":
        return geom["coordinates"]
    return []


def r4(pts):
    return [[round(x, 4), round(y, 4)] for x, y in pts]


def build(border_gj, rivers_gj):
    feats = border_gj["features"] if border_gj.get("type") == "FeatureCollection" else [border_gj]
    border = [r4(simplify([tuple(p[:2]) for p in ring], 0.004)) for f in feats for ring in rings(f["geometry"])]
    rivers = []
    for f in rivers_gj.get("features", []):
        p = f.get("properties") or {}
        name = p.get("name_en") or p.get("name") or ""
        for ln in lines(f.get("geometry")):
            for piece in clip([tuple(q[:2]) for q in ln]):
                s = simplify(piece, 0.006)
                if len(s) >= 2:
                    rivers.append({"name": name, "coords": r4(s)})
    return {"border": border, "rivers": rivers,
            "sources": {"border": "world-countries (mledoze/countries), ODbL", "rivers": "Natural Earth 1:10m, public domain"}}


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    print("Downloading Nepal's border...")
    border = get(BORDER_URL)
    print("Downloading river lines (Natural Earth, a few MB)...")
    try:
        rivers = get(RIVERS_URL)
    except RuntimeError as e:   # keep the real border anyway; the app draws approximate river courses
        print(f"  {e}\n  Saving the border only. Run again later for the rivers.")
        rivers = {"features": []}
    data = build(border, rivers)
    if not data["border"]:
        raise SystemExit("The border file had no outline. Nothing written.")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    names = sorted({r["name"] for r in data["rivers"] if r["name"]})
    print(f"Border: {sum(len(r) for r in data['border'])} points. Rivers in the map area: {len(data['rivers'])} lines.")
    print("River names found: " + (", ".join(names) or "(none)"))
    for rid, pat in MATCH.items():
        hit = sorted({n for n in names if re.search(pat, n, re.I)})
        print(f"  {rid:<20} {'highlighted: ' + ', '.join(hit) if hit else 'no named line -> approximate course'}")
    print(f"Saved {OUT} ({os.path.getsize(OUT) // 1024} KB). Restart server.py.")


if __name__ == "__main__":
    main()
