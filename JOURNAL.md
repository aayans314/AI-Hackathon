# Build journal (times ET, Sat Oct 31)

## ~00:25 — Plan locked
- Phase 1 Predict: rain-driven flood forecast (ML) + NDWI lake growth (CV) + surge arrival time.
- Phase 2 Respond: social media triage (Claude). Phase 3 Rebuild: vision slide.
- Deadline: video uploaded by 09:30 (form closes 10:00).

## ~01:00 — Forecast pipeline DONE (tested offline)
- fetch_data.py: Open-Meteo GloFAS discharge + ERA5 rain (5-point box). Retries, clear errors.
- features.py: discharge level/changes, 3/7/14/30-day rain, season. No future leakage.
- train_forecast.py: task = "below danger today, crosses within 3 days?". Gradient boosting.
  Split: train 1990-2013, val 2014-16 (picks alert threshold, F2), test 2017+.
  Compared against rain-only baseline. Reports event hit rate + lead time + false alarms/yr.
- predict_now.py: live risk for yesterday's date, saves JSON.
- Tests: mocked HTTP parsing, rain averaging, gap handling, live assess(). PASS.
- Not yet run on real data (sandbox has no internet).

## ~01:00 — Social parser DONE (tested offline)
- Claude Haiku 5.5 via tool use, batches of 20. Posts treated as untrusted data.
- Validates every field; skipped posts go to manual review, never dropped.
- Merges duplicates across spellings/scripts (Sankhamul/Shankhamul/शंखमूल).
- Queues: action (ranked) / verify-first (rumors) / missing persons / offers -> matches / official / ignored.
- Tests: fake SDK client (tool_use, text fallback, garbage), coercion, txt input. PASS.
- Bug fixed: food offer was matched to insulin need -> now matches by offered resource.

## ~01:15 — Laptop install checked
- Windows, Python 3.11, anthropic SDK 2.3.0. Read migration guide: no changes needed for our code.
- pip conflicts are pre-existing, unrelated packages. Ignored on purpose.
- Hardened Windows output encoding (Nepali text when redirected). Tests PASS on laptop.

## ~01:30 — First live data
- Smoke test OK (Open-Meteo reachable, no key needed).
- Probe: config point 85.19 was a side stream (11.6 m3/s). Trishuli main stem at 85.14 (~194 m3/s).
  Fixed config.py. Probe every other station before fetching it.

## ~01:45 — Trishuli model trained on real (GloFAS) data
- Danger level 598.7 m3/s. Test 2017-2026: warned 25/30 crossings (baseline 11/30),
  median lead 2 days, ~11.7 false-alarm days/yr (same as baseline). ROC-AUC 0.96, PR-AUC 0.46.
- Caveats: simulated discharge; alert threshold hit grid floor 0.05; only 15 val positives.
- Silenced harmless joblib "physical cores" warning on Windows.

## NEXT
1. You: run smoke/probe/fetch/train on real data, send me metrics + plot.
2. Me: NDWI lake-growth script (needs Sentinel-2 TIFFs).
3. Me: surge arrival-time estimator.
4. Me: Claude alert drafter (Nepali + English) reading prediction JSON, human approve step.
5. Me: minimal Streamlit view tying it together.

## Open risks
- Station coordinates unverified -> use --probe.
- Few flood days per station -> noisy metrics. Report honestly.