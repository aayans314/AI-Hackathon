"""Glacial lake growth from Sentinel-2 (NDWI = (Green - NIR) / (Green + NIR), bands B03 and B08).
Water = NDWI > threshold AND dark in NIR. Holes inside the lake (floating ice) are filled.

Put each lake's TIFFs in its own folder. Copernicus file names work as-is:
  data/lakes/imja/2017-10-14..._B03_(Raw).tiff   (any name containing a date or year + B03/B08)

Usage:
  python ndwi_lakes.py                       # all lakes under data/lakes
  python ndwi_lakes.py --threshold 0.1       # stricter water test (default 0.0)
"""
import argparse
import json
import os
import re
from collections import defaultdict
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import ndimage

from config import OUT_DIR, write_json

ROOT = os.path.dirname(os.path.abspath(__file__))
BAND_RE = re.compile(r"B0?(3|8)(?!\d)", re.I)
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
YEAR_RE = re.compile(r"(?<!\d)(19|20)(\d{2})(?!\d)")
TRUE_RE = re.compile(r"true.?colou?r", re.I)
SENS_NIR = (0.13, 0.15, 0.18)  # NIR cut-offs near the default, for a sensitivity range


def read_band(path):
    """Return (float array, tags dict with keys 33550/33922/34735 if present)."""
    try:
        import tifffile
        with tifffile.TiffFile(path) as tf:
            page = tf.pages[0]
            arr = page.asarray()
            tags = {k: page.tags[k].value for k in (33550, 33922, 34735) if k in page.tags}
    except Exception:  # e.g. LZW without imagecodecs -> Pillow can read it
        from PIL import Image
        with Image.open(path) as im:
            arr = np.array(im)
            tags = {k: im.tag_v2.get(k) for k in (33550, 33922, 34735) if im.tag_v2.get(k) is not None}
    arr = np.asarray(arr, dtype=np.float64)
    if arr.ndim == 3:  # single band saved with a channel axis
        arr = arr[..., 0] if arr.shape[-1] <= 4 else arr[0]
    return arr, tags


def read_rgb(path):
    """True-colour TIFF -> HxWx3 floats in 0..1 (contrast-stretched), or None."""
    try:
        import tifffile
        arr = tifffile.imread(path)
    except Exception:
        try:
            from PIL import Image
            arr = np.array(Image.open(path))
        except Exception:
            return None
    arr = np.asarray(arr, dtype=np.float64)
    if arr.ndim == 3 and arr.shape[0] in (3, 4) and arr.shape[-1] not in (3, 4):
        arr = np.moveaxis(arr, 0, -1)
    if arr.ndim != 3 or arr.shape[-1] < 3:
        return None
    rgb = arr[..., :3]
    fin = rgb[np.isfinite(rgb)]
    if not fin.size:
        return None
    lo, hi = np.percentile(fin, 1), np.percentile(fin, 99)
    if hi <= lo:
        return np.zeros_like(rgb)
    return np.clip((np.nan_to_num(rgb, nan=lo) - lo) / (hi - lo), 0, 1)


def save_scene_picture(path, mask, ndwi, rgb=None):
    """One picture per year: true colour (or water index) with the detected lake outline in yellow."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    use_rgb = rgb is not None and rgb.shape[:2] == mask.shape
    h, w = mask.shape
    fig = plt.figure(figsize=(8, 8 * h / max(w, 1)))
    ax = fig.add_axes([0, 0, 1, 1])
    if use_rgb:
        ax.imshow(rgb)
    else:
        ax.imshow(ndwi, cmap="RdBu", vmin=-1, vmax=1)
    if mask.any():
        ax.contour(mask, levels=[0.5], colors="#ffd400", linewidths=2)
    ax.axis("off")
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return "true colour" if use_rgb else "water index"


def pixel_size_m(tags, shape, fallback):
    """Pixel width/height in metres from GeoTIFF tags (handles degrees or metres)."""
    scale = tags.get(33550)
    if not scale:
        return fallback, fallback, "assumed"
    sx, sy = float(scale[0]), float(scale[1])
    geographic = sx < 0.01  # degrees, not metres
    keys = tags.get(34735)
    if keys and len(keys) >= 4:
        for i in range(4, 4 + 4 * int(keys[3]), 4):
            if i + 3 < len(keys) and keys[i] == 1024:  # GTModelTypeGeoKey: 1 projected, 2 geographic
                geographic = keys[i + 3] == 2
    if not geographic:
        return sx, sy, "geotiff"
    tie = tags.get(33922)
    lat = float(tie[4]) - sy * (shape[0] / 2 - float(tie[1])) if tie and len(tie) >= 6 else 28.0
    return sx * 111320.0 * np.cos(np.radians(lat)), sy * 110540.0, "geotiff(deg)"


def find_scenes(folder):
    """{date_key: {'3': path, '8': path}} from file names."""
    scenes = defaultdict(dict)
    other = 0
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith((".tif", ".tiff")):
            continue
        b = BAND_RE.search(f)
        if not b:
            other += 1  # e.g. True_color.tiff: used only for the picture
            if TRUE_RE.search(f):
                d0 = DATE_RE.search(f)
                y0 = YEAR_RE.search(f)
                k0 = f"{d0.group(1)}-{d0.group(2)}-{d0.group(3)}" if d0 else (f"{y0.group(1)}{y0.group(2)}" if y0 else None)
                if k0:
                    scenes[k0]["tc"] = os.path.join(folder, f)
            continue
        d = DATE_RE.search(f)
        key = f"{d.group(1)}-{d.group(2)}-{d.group(3)}" if d else None
        if key is None:
            y = YEAR_RE.search(f)
            key = f"{y.group(1)}{y.group(2)}" if y else None
        if key:
            scenes[key][b.group(1)] = os.path.join(folder, f)
        else:
            print(f"  skip {f} (no date or year in the name)")
    if other:
        print(f"  ({other} non-band TIFFs: true-colour ones are used for the pictures)")
    return {k: v for k, v in sorted(scenes.items()) if "3" in v and "8" in v}


def to_reflectance(g, n):
    """Copernicus 32-bit float is 0-1 reflectance; some exports are 0-10000 digital numbers.
    Decide ONCE for both bands (median, robust to bright outliers) so they stay comparable."""
    both = np.concatenate([g[np.isfinite(g)], n[np.isfinite(n)]])
    if both.size and np.median(both) > 20:
        return g / 10000.0, n / 10000.0
    return g, n


def lake_mask(green, nir, threshold, nir_max=0.15):
    """Water: NDWI above threshold AND dark in near-infrared (snow/ice/cloud are bright in NIR)."""
    valid = np.isfinite(green) & np.isfinite(nir) & (green > 0) & (nir >= 0)  # dark water can be NIR 0
    ndwi = np.full(green.shape, np.nan)
    ndwi[valid] = (green[valid] - nir[valid]) / (green[valid] + nir[valid])
    water = valid & (ndwi > threshold) & (nir < nir_max)
    labels, n = ndimage.label(water, structure=np.ones((3, 3)))
    if n == 0:
        return ndwi, water, "none"
    cy, cx = green.shape[0] // 2, green.shape[1] // 2
    win = labels[max(cy - 2, 0):cy + 3, max(cx - 2, 0):cx + 3]
    centre = [l for l in np.unique(win) if l]
    if centre:  # the water body at the centre of the box you drew
        lid, how = int(np.bincount(win[win > 0]).argmax()), "centre"
    else:
        lid, how = int(np.bincount(labels.ravel())[1:].argmax() + 1), "largest"
    open_water = labels == lid
    # Floating ice and very turbid patches are bright in NIR but still part of the lake.
    return ndwi, ndimage.binary_fill_holes(open_water), how


def decimal_year(key):
    return int(key[:4]) + ((int(key[5:7]) - 0.5) / 12 if len(key) >= 7 else 0.5)


def analyse_lake(name, folder, threshold, fallback_px, nir_max=0.15, img_dir=None):
    scenes = find_scenes(folder)
    rows, panels = [], []
    for key, paths in scenes.items():
        g, gt = read_band(paths["3"])
        n, _ = read_band(paths["8"])
        g, n = to_reflectance(g, n)
        if g.shape != n.shape:
            print(f"  {name} {key}: B03 {g.shape} and B08 {n.shape} differ, skipped")
            continue
        px, py, src = pixel_size_m(gt, g.shape, fallback_px)
        ndwi, mask, how = lake_mask(g, n, threshold, nir_max)
        area = float(mask.sum() * px * py / 1e6)
        valid_frac = float(np.isfinite(ndwi).mean())
        rng = [float(lake_mask(g, n, threshold, v)[1].sum() * px * py / 1e6) for v in SENS_NIR]
        ok = np.isfinite(ndwi)
        snow_px = (g > 0.4) & (n > 0.3) & ok
        snow = float(snow_px.sum() / max(ok.sum(), 1))
        ring = ndimage.binary_dilation(mask, iterations=3) & ~mask
        edge_snow = float(snow_px[ring].mean()) if ring.any() else 0.0
        flags = ["snow touching lake"] if edge_snow > 0.3 else []
        rows.append({"lake": name, "date": key, "area_km2": round(area, 4), "pixels": int(mask.sum()),
                     "pixel_m": [round(px, 2), round(py, 2)], "pixel_size_source": src,
                     "picked": how, "valid_fraction": round(valid_frac, 3),
                     "snow_fraction": round(snow, 3), "edge_snow_fraction": round(edge_snow, 3), "flags": flags,
                     "area_range_km2": [round(min(rng), 4), round(max(rng), 4)],
                     "lake_ndwi_median": round(float(np.median(ndwi[mask])), 3) if mask.any() else None,
                     "lake_nir_median": round(float(np.median(n[mask])), 3) if mask.any() else None})
        if img_dir:
            rgb = read_rgb(paths["tc"]) if paths.get("tc") else None
            kind = save_scene_picture(os.path.join(img_dir, f"{name}_{key}.png"), mask, ndwi, rgb)
            rows[-1]["image"] = f"lakes/{name}_{key}.png"
            rows[-1]["image_kind"] = kind
        panels.append((key, ndwi, mask, area, rows[-1]))
        r = rows[-1]
        print(f"  {name} {key}: {area:.3f} km2 [range {min(rng):.2f}-{max(rng):.2f}] "
              f"({mask.sum()} px @ {px:.1f}x{py:.1f} m, {src}, {how}) "
              f"snow {snow:.0%} (at lake edge {edge_snow:.0%}), lake NDWI {r['lake_ndwi_median']}, NIR {r['lake_nir_median']}"
              f"{'  [' + ', '.join(flags) + ']' if flags else ''}")
        if mask.sum() == 0:
            fin = ndwi[np.isfinite(ndwi)]
            if valid_frac < 0.05:
                print(f"    -> EMPTY image (green max {np.nanmax(g) if np.isfinite(g).any() else 'nan'}, "
                      f"nir max {np.nanmax(n) if np.isfinite(n).any() else 'nan'}): no satellite pass that day. "
                      f"Pick a date the calendar highlights.")
            else:
                print(f"    -> image has data but no water (NDWI 5/50/95% = "
                      f"{np.percentile(fin, 5):.2f}/{np.percentile(fin, 50):.2f}/{np.percentile(fin, 95):.2f}): "
                      f"cloud, ice or snow over the lake? Check the True color image.")
    clean = [r["area_km2"] for r in rows if r["pixels"] > 0 and not r["flags"]]
    if len(clean) >= 2:  # a suggestion only: a human decides (see review below)
        med = float(np.median(clean))
        for r in rows:
            if r["pixels"] > 0 and abs(r["area_km2"] - med) > 0.4 * med:
                r["flags"].append(f"area far from median {med:.2f} km2")
    review = load_review(folder)
    for r in rows:
        h = review.get(r["date"])
        r["auto_flags"] = r.pop("flags")
        r["human"] = h
        r["used"] = r["pixels"] > 0 and ((h["decision"] == "accept") if h else not r["auto_flags"])
        who = f"{h['decision'].upper()} by {h['by']}: {h['reason']}" if h else "not reviewed"
        print(f"    {r['date']}: auto flags {r['auto_flags'] or 'none'} | human: {who} | "
              f"{'USED' if r['used'] else 'not used'}")
    return rows, panels


# ---------- human review: the system suggests, a person decides which outlines are right ----------
def load_review(folder):
    path = os.path.join(folder, "review.json")
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}


def save_review(folder, dates, decision, by, reason):
    rev = load_review(folder)
    for d in dates:
        rev[d] = {"decision": decision, "by": by, "reason": reason,
                  "time": datetime.now().isoformat(timespec="seconds")}
    json.dump(rev, open(os.path.join(folder, "review.json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)


def growth(rows):
    used = [r for r in rows if r["used"]]
    if len(used) < 2:
        return None
    t = np.array([decimal_year(r["date"]) for r in used])
    a = np.array([r["area_km2"] for r in used])
    slope = float(np.polyfit(t, a, 1)[0]) if np.ptp(t) > 0 else 0.0
    base = a[0] if a[0] > 0 else np.nan
    r0, r1 = used[0]["area_range_km2"], used[-1]["area_range_km2"]
    return {"first": used[0]["date"], "last": used[-1]["date"],
            "area_first_km2": float(a[0]), "area_last_km2": float(a[-1]),
            "change_pct": float((a[-1] - a[0]) / base * 100) if base == base else None,
            "trend_km2_per_year": slope,
            "trend_pct_per_year": float(slope / base * 100) if base == base else None,
            "scenes_used": [r["date"] for r in used],
            "human_reviewed": all(r["human"] for r in used),
            "range_first_km2": r0, "range_last_km2": r1,
            "change_beyond_uncertainty": bool(r1[0] > r0[1] or r1[1] < r0[0])}


def plot_lake(name, panels, g, out):
    k = len(panels)
    fig, axes = plt.subplots(1, k + 1, figsize=(3.2 * (k + 1), 3.6))
    axes = np.atleast_1d(axes)
    for ax, (key, ndwi, mask, area, r) in zip(axes, panels):
        ax.imshow(ndwi, cmap="RdBu", vmin=-1, vmax=1)
        ax.contour(mask, levels=[0.5], colors="yellow", linewidths=1)
        h = r["human"]
        if h:
            tag, col = f"{h['decision'].upper()}ED (human)", "green" if h["decision"] == "accept" else "red"
        elif r["auto_flags"]:
            tag, col = "auto-flagged", "darkorange"
        else:
            tag, col = "not reviewed", "black"
        ax.set_title(f"{key}\n{area:.3f} km2 - {tag}", fontsize=9, color=col)
        ax.axis("off")
    ax = axes[-1]
    ok = [p for p in panels if p[4]["used"]]
    bad = [p for p in panels if not p[4]["used"] and p[4]["pixels"] > 0]
    if ok:
        ax.errorbar([decimal_year(p[0]) for p in ok], [p[3] for p in ok],
                    yerr=[[max(0.0, p[3] - p[4]["area_range_km2"][0]) for p in ok],
                          [max(0.0, p[4]["area_range_km2"][1] - p[3]) for p in ok]],
                    fmt="o-", capsize=3, label="used (bar = NIR cut-off 0.13-0.18)")
    if bad:
        ax.plot([decimal_year(p[0]) for p in bad], [p[3] for p in bad], "x", color="red", label="not used")
    ax.legend(fontsize=7)
    ax.set_title("lake area (km2)", fontsize=9)
    if g and g["trend_pct_per_year"] is not None:
        ax.set_xlabel(f"trend {g['trend_pct_per_year']:+.1f}%/yr")
    fig.suptitle(f"{name}: NDWI water (blue) and detected lake outline (yellow)", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join(ROOT, "data", "lakes"))
    ap.add_argument("--threshold", type=float, default=0.0)
    ap.add_argument("--pixel-m", type=float, default=10.0, help="used only if the TIFF has no geo tags")
    ap.add_argument("--nir-max", type=float, default=0.15, help="water must be darker than this in NIR")
    ap.add_argument("--lake", help="lake folder name for --accept/--reject")
    ap.add_argument("--accept", help="dates whose outline matches the shoreline, comma-separated")
    ap.add_argument("--reject", help="dates whose outline is wrong, comma-separated")
    ap.add_argument("--by", default="reviewer")
    ap.add_argument("--reason", default="")
    a = ap.parse_args()
    if not os.path.isdir(a.root):
        raise SystemExit(f"No folder {a.root}. Make data/lakes/<lake_name>/ and put the TIFFs there.")
    if a.accept or a.reject:
        if not a.lake or not os.path.isdir(os.path.join(a.root, a.lake)):
            raise SystemExit("Give --lake <folder name> with --accept/--reject.")
        for dates, dec in ((a.accept, "accept"), (a.reject, "reject")):
            if dates:
                save_review(os.path.join(a.root, a.lake), [d.strip() for d in dates.split(",")], dec,
                            a.by, a.reason or ("outline follows the whole shoreline" if dec == "accept"
                                               else "outline misses part of the lake or leaks"))
        print(f"Saved review for {a.lake}.\n")
    out_dir = OUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    summary, all_rows = [], []
    for name in sorted(os.listdir(a.root)):
        folder = os.path.join(a.root, name)
        if not os.path.isdir(folder):
            continue
        print(f"[{name}]")
        rows, panels = analyse_lake(name, folder, a.threshold, a.pixel_m, a.nir_max,
                                    img_dir=os.path.join(out_dir, "lakes"))
        if not rows:
            print("  no complete B03+B08 pairs found")
            continue
        g = growth(rows)
        plot_lake(name, panels, g, os.path.join(out_dir, f"lake_{name}.png"))
        all_rows += rows
        summary.append({"lake": name, "scenes": len(rows), **(g or {})})
    ranked = sorted(summary, key=lambda s: -(s.get("trend_pct_per_year") or -1e9))
    write_json(os.path.join(out_dir, "lakes_summary.json"),
               {"threshold": a.threshold, "nir_max": a.nir_max, "ranking": ranked, "scenes": all_rows}, indent=2)
    print("\n=== RANKING: fastest-growing lakes first (where to put sensors) ===")
    for i, s in enumerate(ranked, 1):
        if s.get("trend_pct_per_year") is None:
            print(f"{i}. {s['lake']}: need 2+ usable scenes")
        else:
            print(f"{i}. {s['lake']}: {s['area_first_km2']:.3f} -> {s['area_last_km2']:.3f} km2 "
                  f"({s['first']} to {s['last']}), trend {s['trend_pct_per_year']:+.1f}%/yr, "
                  f"{len(s['scenes_used'])} scenes, "
                  f"{'human-reviewed' if s['human_reviewed'] else 'NOT human-reviewed (auto flags only)'}")
            print(f"   ranges {s['range_first_km2']} -> {s['range_last_km2']} km2: change "
                  f"{'IS' if s['change_beyond_uncertainty'] else 'is NOT'} larger than the cut-off sensitivity")
    print(f"Saved {out_dir}: lakes_summary.json, lake_<name>.png")


if __name__ == "__main__":
    main()
