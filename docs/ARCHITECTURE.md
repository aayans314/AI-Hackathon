# Architecture

```
                 Open-Meteo (no key)                 Copernicus Browser (manual download)
           GloFAS discharge + ERA5 rain               Sentinel-2 B03 + B08 GeoTIFFs
                       |                                         |
                 fetch_data.py                              ndwi_lakes.py ---- review.json (person)
                       |                                         |
          features.py -> train_forecast.py               lakes_summary.json, lake_<name>.png
                       |                                         |
                 predict_now.py                                  |
                       |                                         |
          prediction_<station>.json     surge_eta.py -> surge_eta.json
                       \_______________________|_________________/
                                               |
                                        draft_alert.py  (Claude or template)
                                               |
                                person: approve / edit / reject -> alert_log.jsonl

   posts (.json/.csv/.txt) -> social_parser.py (Claude) -> triage.json -> dispatcher

   app.py (Streamlit) reads and drives all of the above. doctor.py checks the setup.
```

All outputs go to one folder, `config.OUT_DIR` (`outputs/`, or `$SAJAG_OUT` when set; tests set it to a
temp folder so they never touch real results).

## River forecast

- **Data** (`fetch_data.py`): daily GloFAS v4 river discharge at the station point (Open-Meteo Flood API)
  and ERA5 daily rain averaged over 5 points (centre and ±0.25°) (Open-Meteo Archive API). Gaps stay NaN
  on a continuous daily index. `--probe` prints mean discharge on a 3×3 grid (±0.05°) because a 5 km grid
  can snap to the wrong river; the Trishuli point was moved from 85.19 to 85.14 this way.
- **Task**: river is below danger level today; will it cross within the next 3 days? (Onset only. Days
  already above danger are excluded, otherwise "it's high, it stays high" inflates the score.)
- **Danger level**: 99th percentile of 1990–2013 discharge (598.7 m³/s at Betrawati).
- **Features** (`features.py`): discharge relative to danger level, its 1/2/3/7-day changes, 7-day max,
  rain today and 3/7/14/30-day sums, season (day-of-year sine/cosine). Only data up to day t.
  `--future-rain` adds the next 3 days of observed rain as a stand-in for a perfect forecast (optimistic).
- **Model**: scikit-learn HistGradientBoostingClassifier, balanced class weights.
- **Split by time**: train 1990–2013, validation 2014–2016 (picks the alert threshold maximising F2,
  because a missed flood is worse than a false alarm), test 2017–now, never seen in training.
- **Baselines**: heavy 3-day rain (above training 95th percentile); river already high (cut-off picked
  on validation the same way). Reported: day-level precision/recall, PR-AUC, ROC-AUC, events warned,
  first-of-season events warned, median lead time, false-alarm days per year.
- **Live** (`predict_now.py`): last 60 days of discharge + recent and forecast rain, same features.

## Glacial lakes

- **Input**: per lake folder, B03 (green) and B08 (near-infrared) TIFFs. File names are parsed for a
  date (or year) and band, so Copernicus names work as downloaded. Pixel size comes from GeoTIFF tags
  (metres, or degrees converted at the scene latitude). Reads with tifffile, falls back to Pillow.
- **Reflectance**: one scaling decision for both bands (median > 20 means 0–10000 digital numbers).
- **Water**: NDWI = (G − NIR)/(G + NIR) > 0 **and** NIR < 0.15. Snow and ice are bright in NIR, water is
  dark; without the second test fresh snow merged with the lake (areas of 2–14 km² instead of ~1.5).
- **Lake**: the connected water body at the centre of the box (else the largest), holes filled
  (floating ice inside the lake counts as lake).
- **QA flags (suggestions)**: snow touching the lake edge (>30% of a 3-pixel ring); area more than 40%
  from the median of unflagged scenes; empty image (no satellite pass); data but no water (cloud/ice).
- **Human review**: `--accept/--reject --by --reason` writes `review.json`. A reviewed decision overrides
  the flags. Trend uses accepted scenes, or unflagged ones if nobody reviewed.
- **Sensitivity**: area recomputed with NIR cut-offs 0.13 / 0.15 / 0.18; the change is reported as
  beyond uncertainty only if the ranges don't overlap.
- **Ranking**: lakes ordered by growth % per year (where to put sensors first).

## Surge arrival times

- Observed 26 Aug 2026 times: border gauge 08:40, Syaphrubesi 08:50, Betrawati 09:20, Devghat 15:20.
- Between observed points: linear in approximate river km. Detection anywhere shifts all times.
- Silent-gauge alarm: a gauge that stops reporting for more than twice its interval during a risk period.
- Satellite what-if adds the hours a blockage was visible (IRDR estimate 18–19 h). It says a breach
  may come, not when.

## Social media triage (Claude)

- Model `claude-haiku-5-5` (fast, cheap) via tool use (`record_reports`), batches of 20 posts,
  `tool_choice: auto` (adaptive thinking is on by default), JSON-in-text fallback, one retry.
- System prompt: posts are untrusted data; urgency scale 0–5 defined; rumor risk defined; consistent
  English spellings for places.
- `clean()` coerces every field (enums, ranges, ints). Posts the model skipped get a "manual review" record.
- Dedup: same category + place names ≥ 0.8 similar (SequenceMatcher) + within 6 h. Most common spelling wins.
- Routing: clusters with no first-hand or official report and medium/high rumor risk go to "verify first".
- Ranking (suggestion): urgency, then vulnerable people present, then scale (people or households),
  then number of reports. Offers of help are matched by what they offer (food -> food needs first).
- `--save-cache` stores Claude's answers; `--mock` replays them, so the demo works offline.

## Alerts (Claude)

- Facts are built only from our own outputs (`facts_surge/forecast/lake`).
- Claude drafts severity, audience, English, Nepali and an uncertainty note via tool use
  (`write_alert`); template fallback if there is no key or the call fails.
- `unverified_numbers()` extracts every number and time from both texts (Nepali digits converted) and
  flags any not present in the facts.
- `review()` records decision, reviewer, reason, facts, AI draft, final text, flags, `sent: false`.

## Windows notes

- UTF-8 output is forced at import in modules that print Nepali, and the test runner sets
  `PYTHONIOENCODING=utf-8`; every change is tested under cp1252 too.
- joblib's physical-core probe fails on some Windows installs; `LOKY_MAX_CPU_COUNT` is set to cores − 1
  so it is skipped.

## Tests (`python tests/run_all.py`, all offline)

| Test | Covers |
|---|---|
| make_synthetic_series + train_forecast | end-to-end training on a synthetic monsoon series |
| test_offline | API parsing with mocked HTTP, rain averaging, gap handling, live assessment |
| test_parser | fake SDK client (tool_use, text fallback, garbage), coercion, skipped posts, .txt input |
| test_ndwi | synthetic GeoTIFFs: degrees/metres, zlib/LZW, river ignored, snow not merged, iceberg filled, empty/cloud diagnostics, jump flags, human review, scaling bug regression |
| test_surge | observed times exact, ordering, shifting detection point, silence alarm |
| test_alert | templates never invent numbers, number check incl. Nepali digits, fake Claude, all review paths |
| test_app | the dashboard against a stand-in Streamlit: draft, triage, approve, edit, reject, lake accept, empty states |
| test_doctor | setup report, API error -> fix mapping |
