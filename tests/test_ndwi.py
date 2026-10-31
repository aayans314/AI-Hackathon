"""Offline NDWI test with synthetic GeoTIFFs (growing lake + a river to ignore)."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import _testenv  # noqa: F401  (temp output folder)
import os, sys, json, shutil, subprocess, tempfile
import numpy as np, tifffile
from PIL import Image
from PIL.TiffImagePlugin import ImageFileDirectory_v2
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, "..")
sys.path.insert(0, root)
import ndwi_lakes as nl

tmp = tempfile.mkdtemp(); lakes = os.path.join(tmp, "lakes")
lat0, H, W = 27.90, 200, 200
sx, sy = 10 / (111320 * np.cos(np.radians(lat0))), 10 / 110540     # exactly 10 m pixels, in degrees
yy, xx = np.mgrid[0:H, 0:W]

def scene(radius):
    lake = (yy - 100) ** 2 + (xx - 100) ** 2 <= radius ** 2
    river = (xx >= 5) & (xx <= 15)                                      # long strip at the edge, bigger than lake
    water = lake | river
    g = np.where(water, 0.08, 0.10).astype(np.float32)                  # water: green > nir
    n = np.where(water, 0.02, 0.25).astype(np.float32)
    return g, n, int(lake.sum())

# Lake A: Copernicus-style names, degree GeoTIFF tags, zlib (tifffile path)
os.makedirs(os.path.join(lakes, "imja"))
geokeys = (1, 1, 0, 1, 1024, 0, 1, 2)                                    # GTModelType = geographic
truth = {}
for date, r in (("2017-10-14", 40), ("2021-10-12", 48), ("2025-10-10", 55)):
    g, n, px = scene(r); truth[date] = px * 100 / 1e6
    for band, arr in (("B03", g), ("B08", n)):
        f = os.path.join(lakes, "imja", f"{date}-00_00_{date}-23_59_Sentinel-2_L2A_{band}_(Raw).tiff")
        tifffile.imwrite(f, arr, compression="zlib", extratags=[
            (33550, "d", 3, (sx, sy, 0.0), True),
            (33922, "d", 6, (0.0, 0.0, 0.0, 86.9, lat0 + sy * H / 2, 0.0), True),
            (34735, "H", 8, geokeys, True)])

# Lake B: simple names, metre pixels, LZW via Pillow (fallback path), no date only year
os.makedirs(os.path.join(lakes, "tsho_rolpa"))
for year, r in (("2018", 30), ("2024", 31)):
    g, n, px = scene(r)
    for band, arr in (("B03", g), ("B08", n)):
        ifd = ImageFileDirectory_v2(); ifd[33550] = (20.0, 20.0, 0.0); ifd.tagtype[33550] = 12
        Image.fromarray(arr, mode="F").save(os.path.join(lakes, "tsho_rolpa", f"tsho_rolpa_{year}_{band}.tif"),
                                             compression="tiff_lzw", tiffinfo=ifd)
open(os.path.join(lakes, "imja", "notes.txt"), "w").write("ignore me")
tc = np.zeros((H, W, 3), np.float32); tc[..., 0] = 0.3; tc[..., 2] = np.linspace(0, 1, W)[None, :]   # varied colours
tifffile.imwrite(os.path.join(lakes, "imja", "2017-10-14-00_00_2017-10-14-23_59_Sentinel-2_L2A_True_color.tiff"), tc)
# Lake D: fresh snow touching the lake (snow NDWI > 0 but bright NIR) + one leaky "jump" scene
os.makedirs(os.path.join(lakes, "snowlake"))
lake_px = {}
for date, r, snowy in (("2019-10-05", 40, False), ("2021-10-04", 41, True), ("2023-10-09", 42, False),
                       ("2025-10-13", 43, False)):
    lake = (yy - 100) ** 2 + (xx - 100) ** 2 <= r ** 2
    g = np.where(lake, 0.08, 0.80 if snowy else 0.10).astype(np.float32)
    n = np.where(lake, 0.02, 0.70 if snowy else 0.25).astype(np.float32)
    if date == "2025-10-13":                     # dark wet ground joined to lake -> fake huge area
        leak = (yy > 100) & (yy < 190) & (xx > 20) & (xx < 190)
        g = np.where(leak | lake, 0.08, g).astype(np.float32); n = np.where(leak | lake, 0.02, n).astype(np.float32)
    lake_px[date] = int(lake.sum())
    for band, arr in (("B03", g), ("B08", n)):
        tifffile.imwrite(os.path.join(lakes, "snowlake", f"{date}-00_00_{date}-23_59_Sentinel-2_L2A_{band}_(Raw).tiff"), arr)

# Lake C: empty download (no pass) and cloudy scene -> must explain, not crash
os.makedirs(os.path.join(lakes, "zz_bad"))
for date, (gv, nv) in (("2019-09-01", (0.0, 0.0)), ("2021-09-01", (0.6, 0.62))):
    for band, v in (("B03", gv), ("B08", nv)):
        tifffile.imwrite(os.path.join(lakes, "zz_bad", f"{date}-00_00_{date}-23_59_Sentinel-2_L2A_{band}_(Raw).tiff"),
                         np.full((H, W), v, np.float32))

r = subprocess.run([sys.executable, os.path.join(root, "ndwi_lakes.py"), "--root", lakes],
                   cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout[-2200:]); assert r.returncode == 0, r.stderr
assert "EMPTY image" in r.stdout and "no water" in r.stdout and "non-band TIFFs" in r.stdout
s = json.load(open(os.path.join(_testenv.OUT, "lakes_summary.json")))
for row in s["scenes"]:
    if row["lake"] == "imja":
        assert abs(row["area_km2"] - truth[row["date"]]) < 1e-3, row      # river ignored, area exact
        assert row["picked"] == "centre" and row["pixel_size_source"] == "geotiff(deg)", row
        assert abs(row["pixel_m"][0] - 10) < 0.05 and abs(row["pixel_m"][1] - 10) < 0.05, row
    elif row["lake"] == "tsho_rolpa":
        assert row["pixel_m"] == [20.0, 20.0], row                         # metre tags read via Pillow
assert s["ranking"][0]["lake"] == "imja", s["ranking"]
assert [x for x in s["ranking"] if x["lake"] == "zz_bad"][0].get("trend_pct_per_year") is None                    # fastest grower first
assert os.path.exists(os.path.join(_testenv.OUT, "lake_imja.png"))
sn = {r["date"]: r for r in s["scenes"] if r["lake"] == "snowlake"}
assert sn["2021-10-04"]["pixels"] == lake_px["2021-10-04"], sn["2021-10-04"]     # snow NOT merged
assert "snow touching lake" in sn["2021-10-04"]["auto_flags"]
assert any("far from median" in f for f in sn["2025-10-13"]["auto_flags"]), sn["2025-10-13"]
g = [x for x in s["ranking"] if x["lake"] == "snowlake"][0]
assert g["scenes_used"] == ["2019-10-05", "2023-10-09"] and not g["human_reviewed"], g
print("snow + jump checks OK")
gg = np.full((50, 50), 0.10); nn = np.full((50, 50), 0.25); gg[:2, :] = 3.0       # bright outliers in green only
g2, n2 = nl.to_reflectance(gg, nn); assert g2.max() == 3.0 and n2.max() == 0.25    # NOT rescaled separately
g3, n3 = nl.to_reflectance(gg * 10000, nn * 10000); assert abs(n3.max() - 0.25) < 1e-9 and abs(g3[10, 10] - 0.10) < 1e-9
w = nl.lake_mask(np.full((9, 9), 0.05), np.zeros((9, 9)), 0.0)[1]; assert w.all()   # NIR exactly 0 = water
print("scaling + NIR=0 checks OK")
im = [x for x in s["ranking"] if x["lake"] == "imja"][0]
assert im["change_beyond_uncertainty"] is True
assert im["range_first_km2"][0] - 1e-3 <= im["area_first_km2"] <= im["range_first_km2"][1] + 1e-3, im
print("uncertainty range OK")
# floating ice inside a lake (bright NIR) must count as lake: holes are filled
gi = np.full((60, 60), 0.10); ni = np.full((60, 60), 0.25)
lake = (yy[:60, :60] - 30) ** 2 + (xx[:60, :60] - 30) ** 2 <= 20 ** 2
gi[lake], ni[lake] = 0.08, 0.02
berg = (yy[:60, :60] - 30) ** 2 + (xx[:60, :60] - 36) ** 2 <= 5 ** 2
gi[berg], ni[berg] = 0.5, 0.45                                       # iceberg
m = nl.lake_mask(gi, ni, 0.0)[1]
assert m.sum() == lake.sum(), (m.sum(), lake.sum())
print("iceberg hole filled OK")
# human review overrides auto flags: accept the snowy 2021 scene, reject 2019
r2 = subprocess.run([sys.executable, os.path.join(root, "ndwi_lakes.py"), "--root", lakes, "--lake", "snowlake",
                     "--accept", "2021-10-04,2023-10-09", "--reject", "2019-10-05", "--by", "tester"],
                    cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
assert r2.returncode == 0, r2.stderr
s2 = json.load(open(os.path.join(_testenv.OUT, "lakes_summary.json")))
g2 = [x for x in s2["ranking"] if x["lake"] == "snowlake"][0]
assert g2["scenes_used"] == ["2021-10-04", "2023-10-09"] and g2["human_reviewed"], g2
rv = json.load(open(os.path.join(lakes, "snowlake", "review.json"), encoding="utf-8"))
assert rv["2019-10-05"]["decision"] == "reject" and rv["2021-10-04"]["by"] == "tester"
print("human review OK")
s3 = json.load(open(os.path.join(_testenv.OUT, "lakes_summary.json")))
im = {r["date"]: r for r in s3["scenes"] if r["lake"] == "imja"}
assert im["2017-10-14"]["image_kind"] == "true colour" and im["2021-10-12"]["image_kind"] == "water index", im["2017-10-14"]
for r in im.values():
    assert os.path.exists(os.path.join(_testenv.OUT, r["image"])), r["image"]
print("one picture per year (true colour when available) OK")
shutil.rmtree(tmp); print("NDWI TESTS PASSED")
