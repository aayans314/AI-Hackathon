# Build journal (times ET, Sat Oct 31; entries after 01:30 corrected at 02:16)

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

## ~01:35 — Trishuli model trained on real (GloFAS) data
- Danger level 598.7 m3/s. Test 2017-2026: warned 25/30 crossings (baseline 11/30),
  median lead 2 days, ~11.7 false-alarm days/yr (same as baseline). ROC-AUC 0.96, PR-AUC 0.46.
- Caveats: simulated discharge; alert threshold hit grid floor 0.05; only 15 val positives.
- Silenced harmless joblib "physical cores" warning on Windows.

## ~01:45 — Live prediction + honesty check
- predict_now OK: Trishuli 2026-10-30 = 108.7 m3/s, 35 mm rain/3d, NORMAL (p~0).
- 2026 events in data: only 2026-07-13 (missed). Aug 26 flood not an "event" in GloFAS -> verify with CSV.
- Plot 2021: first big surge not warned; most warnings are re-crossings near danger level.
  Added persistence baseline (warn if river already near danger, cutoff picked on validation)
  and first-of-season event counts, so we can say honestly what the model adds.
- Windows traceback: warning filter wasn't enough (library prints traceback separately).
  Fixed via LOKY_MAX_CPU_COUNT = cores-1 -> probe skipped. Verified on simulated 8-core machine.

## ~01:50 — Honest forecast verdict + NDWI DONE
- Persistence rule ("river >= 0.86 x danger") warned 26/30 vs model 25/30.
  Model: ~20% fewer false alarms (11.7 vs 14.5/yr); first-of-season 7/9 vs 6/9 (too few to claim).
- 26 Aug 2026 in GloFAS: discharge FALLING 586 -> 572 m3/s, 13 mm rain. Rain models blind to GLOF. Demo moment.
- ndwi_lakes.py: reads Copernicus TIFFs as named, pixel size from GeoTIFF tags (deg or m),
  zlib/LZW, measures the water body at box centre (ignores rivers), ranks lakes by growth %/yr.
- Tests: synthetic GeoTIFFs, exact areas, river ignored, both read paths. PASS.

## ~01:55 — First real NDWI run: 0 water in all 5 scenes
- All dates = Sep 1 (monsoon; likely no pass that day or cloud). Not a code bug.
- Script now diagnoses: EMPTY image vs cloud/ice; quietly ignores True_color files;
  failed scenes excluded from growth trend. Tests for both cases. PASS.

## ~02:00 — Surge ETA DONE + key story facts
- IRDR: avalanche likely dammed river ~18-19 h; breach ~08:30-08:37 on 26 Aug.
- Spotlight Nepal: gauges destroyed before crossing thresholds; warning came by phone (09:00).
  Observed: border 08:40, Syaphrubesi 08:50, Betrawati 09:20. Devghat 15:20 (~7 h).
- surge_eta.py: piecewise calibrated on those points; station-silence alarm; satellite what-if.
  Galchhi estimate 11:10 vs FFD's same-day expectation 10:28 -> intermediate km are rough.
- Tests PASS.

## ~02:10 — Alert drafter DONE
- draft_alert.py: facts only from our outputs -> Claude (Haiku 5.5, tool use) drafts EN + NE.
  Template fallback if no key/network. Number check flags any number not in source (handles Nepali digits).
  Human approve / edit / reject, logged with reviewer + AI draft + final. sent=False always.
- Tests: 3 templates (no invented numbers), number check, fake Claude, all review paths. PASS.

## ~02:25 — Real Imja NDWI was wrong -> fixed
- 5 real scenes (Oct 2019-2026) gave 2-14 km2 (Imja is ~1-1.5). Cause: fresh snow has NDWI > 0
  and merged with the lake; the "+35.8%/yr" trend was an artifact.
- Fix: water must also be dark in NIR (B08 < 0.15); exact-zero pixels = nodata; scene snow %;
  flags for snowy scenes and area jumps (>40% from clean median); trend uses clean scenes only.
- Tests: snow touching lake not merged; snowy + jump scenes excluded from trend. PASS.

## ~02:24 — Two bugs found on laptop, fixed
- test_alert crashed on Windows: review() printed Nepali before stdout was UTF-8.
  Fix: UTF-8 set at import in draft_alert + social_parser; runner forces PYTHONIOENCODING=utf-8.
  Now every test run is also done under cp1252 (Windows) before shipping.
- NDWI 2019 = -1 everywhere: my per-band rescale divided green only (bright outliers).
  Fix: one scaling decision for both bands (median > 20 -> DN). NIR == 0 allowed (dark water).
- Real Imja after NIR fix: 2021 1.21, 2023 1.65, 2025 1.27, 2026 1.82 km2 (plausible range).
  3 of 4 scenes snowy -> trend LOW CONFIDENCE. Re-run after this fix to recover 2019.

## ~02:35 — Imja checked against published values
- After scaling fix: 2019 1.17 (clean), 2023 1.65 (clean); 2021/2025/2026 snowy (excluded).
- Published: 0.03 -> 1.35 km2 from 1962-2013 (~0.026 km2/yr, Thakuri/Bolch 2016);
  +10.15% from 2016-2024 (Bista Sapkota et al., FIG 2026). Expect ~1.4-1.6 km2 in 2019-23.
- Our 2019 looks low (lake NIR 0.144, right at the 0.15 cut-off; turbid water). So our
  "+10.3%/yr" is inflated. Not tuning to the answer: each scene now reports an area RANGE
  over NIR cut-offs 0.12-0.25, error bars on the plot, and whether change > uncertainty.

## ~02:38 — Plot review -> hole filling + edge-snow flag
- 2019 outline had holes on the east (calving front: floating ice / turbid water bright in NIR).
- Fix: fill holes inside the detected lake (floating ice is part of the lake, standard practice).
- Snow flag now = snow touching the lake edge (>30% of a 3-px ring), not snow anywhere in the scene;
  2026 looked clean despite snow elsewhere. Iceberg test added. PASS (also under cp1252).

## ~02:43 — Tests were clobbering real outputs (my bug) + human review for lake outlines
- Tests wrote/deleted files in ./outputs (synthetic "imja" over real lake_imja.png; test_alert
  deleted real surge_eta/prediction/lakes_summary; mock parser overwrote triage.json).
  Fix: config.OUT_DIR (env SAJAG_OUT); every test uses a temp folder. Verified ./outputs untouched.
- Real Imja: only 2023 (1.69) and 2026 (1.84) outlines follow the whole shoreline; 2019/2021/2025
  miss the east (calving front). Median "jump" flag wrongly excluded 2026 (most scenes underestimate).
  No single NIR cut-off works for this turbid lake -> auto flags are now SUGGESTIONS; a person accepts
  or rejects each outline (review.json); only accepted/unflagged scenes enter the trend.
  Sensitivity range narrowed to NIR 0.13-0.18 (0.12 was below the lake's own NIR).
- All tests pass standalone and via runner, under cp1252.

## ~02:50 — Streamlit dashboard DONE
- app.py: Predict (forecast metrics vs both rules, plot, refresh button; lake plots + accept/reject
  outlines with name + reason; surge replay with satellite what-if), Respond (triage queues),
  Approve alerts (editable EN/NE, live number check on edits, approve/reject logged), Rebuild (vision).
- Shows raw script output where useful (behind-the-scenes in demo). Empty states say what to run.
- Tested with a stand-in Streamlit: render, draft, triage, approve, edit (invented number flagged),
  reject (reason required), lake accept, no-name blocked, bad time, empty state. PASS (cp1252 too).
- Not tested in a real browser here (no Streamlit/internet in sandbox): first real run is yours.

## ~02:55 — Engineering pass + documentation (while you were out)
- doctor.py: package/data/output check with next steps; --claude makes one tiny real call and maps
  failures to fixes (bad key, no credits, model ID, rate limit, network). Tested with a fake SDK.
- fetch_data.py default = Trishuli only (Narayani etc. never probed); config marks verified stations.
- README rewritten; docs/ARCHITECTURE.md, docs/RESPONSIBLE_AI.md (the judges' 3 questions),
  docs/SOURCES.md (URLs + reliability notes), docs/DEMO_SCRIPT.md (2:45 shot list, don't-say list).
- All tests pass under cp1252 and UTF-8; outputs/ untouched by tests.

## ~03:05 — .gitignore updated
- Now commits data/lakes/*/review.json (human-review audit trail); ignores everything else in lake
  folders, GIS sidecars (.aux.xml, .ovr), my_posts*/real_posts* (real people's posts), *.joblib,
  .webm/.avi, coverage, logs. Verified with git check-ignore in a throwaway repo.

## ~03:12 — Version drift on laptop + streamlit not on PATH
- tests/test_app.py (and app.py) missing on laptop: an earlier update zip wasn't extracted.
  Fix: one sajag_sync.zip with EVERY project file. run_all.py now names missing test files;
  doctor.py checks all 31 project files.
- `streamlit` not recognized: Windows Store Python puts scripts off PATH. All docs now use
  `python -m streamlit run app.py` and `python -m pip ...`.

## ~03:31 — Frontend rewrite + cost guard
- Feedback: UI read like it was written for the developer. Rewrote app.py for officials/dispatchers:
  question headings, status lights, river chart with danger line, surge progress bars, triage cards,
  message preview (Nepali first), tech notes collapsed, short plain copy, Nepali tab names.
  New: "Team sent" logs dispatch decisions with a name. Markdown escaped (tildes struck through times).
- claude_client.py: every call = haiku-5-5 (cheapest), effort low, thinking off, $0.25 hard cap,
  per-call cost printed + ledger. Retry with defaults if a 400 rejects the cheap settings.
- Tests rewritten/added; all pass (cp1252 + UTF-8); outputs/ and data/ untouched.

## ~03:42 — No-key crash fixed + .env support
- Laptop: key not set in that PowerShell window -> social_parser crashed with an SDK TypeError traceback.
- Fix: parser fails fast with one line saying how to add the key; draft_alert says "standard wording";
  one shared claude_client.explain() for every API error (no key, bad key, no credits, model, rate, network).
- .env support (gitignored): ANTHROPIC_API_KEY loaded once for every script and the dashboard;
  window value wins; handles UTF-8, BOM, UTF-16 (PowerShell 5 Out-File). Tests never load it.
- Garbled EN line in the laptop paste ("Brrtekoshi ... Reason: tion.") is not from the code
  (template is fixed and tested; NE intact): likely type-ahead/copy artifact. Watch for it.

## ~04:18 — Laptop was still running the old code
- doctor said "33 files" and printed the old no-key text: the new sync zip wasn't the one extracted
  (likely saved as "sajag_sync (1).zip"). .env was fine; old config.py doesn't read .env.
- Added BUILD stamp (config.py), shown by doctor.py and the dashboard sidebar.
- "Garbage in words": the Windows console can't shape Devanagari; the bytes are correct (paste shows
  perfect Nepali). draft_alert now says to read Nepali in the dashboard.
- Reject at the prompt now asks for a name (was logging "unknown").
- doctor detects a .env with no ANTHROPIC_API_KEY line; loader accepts $env:/export/set prefixes.

## ~04:32 — First live Claude runs (laptop)
- doctor ping OK. Triage 18 posts: 2553 in + 3583 out = $0.0020, 7 action items, rumors/injection
  handled, cache saved. Alert draft: 931 in + 884 out = $0.0005. Total $0.0026 of $0.25.
- Alert logged as REJECT by "a": Enter at the prompt silently meant reject, then "a" went into the
  name. Fix: prompt repeats until a/e/r; name required.
- Claude's Nepali had Hindi spellings (बाढ़, भोटेकोसी), wrong negative ("नपार गर्नुहोस्"),
  "नपसनुहोस्", stiff "उच्च ठाउँ". Fix: Nepali names in facts, style rules in prompt,
  nepali_warnings() flags Hindi-style spellings in CLI + dashboard + log. Tests added. PASS.

## ~04:41 — Budget raised for accuracy
- Spending OK up to ~$1. Per-job settings (config.TASKS): triage Haiku 5.5 medium + adaptive thinking;
  alerts Sonnet 5.5 medium (Nepali quality); setup ping Haiku low, thinking off. Cap $1.00.
- Ledger now records model per call and prices each model separately; unknown model priced high.
- No more zips: changed files sent one by one with their paths.

## ~04:57 — Dashboard went blank on laptop (after Alerts/Keep)
- Not reproducible here (no browser). Hardened instead: every section (sidebar, river, lakes, surge,
  Respond, Alerts, Rebuild) runs in a guard that shows the error in place, keeps the rest of the page,
  and appends the traceback to outputs/app_errors.log. Catches SystemExit too (it stops a page silently).
- outputs/app_last_run.json: started/finished per run -> tells Python problem vs browser problem.
- All results files now written atomically (temp file + os.replace, retry on Windows lock), ASCII JSON.
  Stress test: 0 half-written reads in 300 writes with a concurrent reader.
- Waiting on: terminal text, F12 console, app_last_run.json from the laptop.

## ~04:58 — Blank dashboard solved
- Laptop app.py contained doctor.py's code (pasted into the wrong file): Streamlit ran the doctor
  report on every page load (visible in the terminal) and drew nothing -> blank page; test_app failed.
- doctor.py now checks each file's contents (signature text) and names the file that was pasted there.
- Sonnet 5.5 alert: correct Nepali (बाढी, भोटेकोशी, पार नगर्नुहोस्), no flags, $0.0082; approved by Aayan.

## ~05:09 — Frontend rebuilt in plain JavaScript (Streamlit removed)
- Feedback: Streamlit UI looked bare and wordy. New: server.py (stdlib http.server, JSON API) + web/
  (index.html, app.js, style.css; vanilla JS, no CDN, works offline). Few words, status colors, charts.
- Rendered in headless Chromium with the real Imja plot, clicked through every tab: no console errors.
  Fixed from screenshots: lake plot too small (now full width), "@" in station name, solid "Team sent"
  buttons (now "Mark sent"), "1 people", internal category codes, decision log moved beside the draft.
- tests/test_server.py: every endpoint, name/reason rules, path traversal blocked. doctor manifest/signatures
  updated; flags leftover app.py / tests/test_app.py. docs/ added to .gitignore. requirements: no streamlit.
- Laptop config.py was old (ImportError write_json): fixed by the full zip.

## ~06:10 — Two roles + flood simulation + frontend revamp
- Feedback: dashboard mixed admin and public needs; too many words; Rebuild weak; lake review UI confusing.
- Landing with two roles. Officials (name + passcode): Rivers, Satellite, Social media, Alerts; cost/build shown.
  Residents: no login; nothing shown until an official approves; then countdown, message, what to do, map.
- sim.py: 08:30 clock, 08:40 surge at Rasuwagadhi, gauge silent, 15 posts in 4 waves read by Claude (or saved
  answers), flood front + town status from real 26 Aug speeds. simulate.py: start/watch/status/reset.
- Approve and send publishes to residents (in-app only). Draft disclaimer removed from message text (UI labels drafts).
- Satellite: one picture per year (true colour + yellow edge when the True_color TIFF exists); accepted years big.
- Removed: Rebuild, lake Keep/Drop UI (CLI only), silent-gauge line outside a flood, tutorial sentences,
  green "all good" alert tags. Social media tab says simulated and where real posts would come from.
- Rendered and clicked through in headless Chromium (official + resident windows): no console errors.
  Fixed from screenshots: clipped map labels, tile seams, toasts overlapping, colours, feed order, etc.
- Tests: test_server (whole demo), test_sim (incl. Claude failing mid-run). All pass, cp1252 + UTF-8.

## ~06:27 — test_doctor failed on the laptop (.env present)
- Real runs read .env fine ("API key: set (from .env)"). Tests skip .env on purpose (SAJAG_NO_DOTENV), but
  doctor then said ".env has no key line" because the file existed -> wrong message -> test failed.
  Fix: test mode says so; malformed vs empty-value .env reported separately; test copy skips .env/TIFFs/git.
  Verified with a .env containing a key: full suite passes, no real Claude calls.

## ~06:35 — Imja reviewed on the laptop
- Accepted 2023-10-09 (1.687) and 2026-10-03 (1.842); rejected 2019, 2021, 2025. Trend +3.1%/yr (2 scenes),
  human-reviewed; change within cut-off sensitivity -> say "consistent with published growth". README updated.

## ~06:55 — More rivers
- add_rivers.py: per station, probe 3x3 grid (pick the wettest cell = main river, skip if < 5 m3/s), save to
  data/station_points.json (config applies it), then fetch_data -> train_forecast -> predict_now; summary table.
- Server: river is clickable once its model exists; status per river (normal/watch/danger/nodata; Bhotekoshi
  turns danger during the simulation). Residents get status words only, no numbers.
- App: status dots on river chips; selecting a river shows its own forecast band; arrival times, map and
  simulation stay Bhotekoshi-only. Resident: other rivers show their status in English and Nepali.
- Tests: test_rivers (probe pick, saved point used by config), test_server extended (2nd river). Rendered: no errors.

## ~07:09 — Maps and past floods for the other rivers
- Laptop: Bagmati added (probe picked 27.61, 85.24, mean 31 m3/s, ~6 km below Chobhar); Narayani hit
  connection resets from Open-Meteo (retry later with --only).
- Other rivers now show "Biggest past floods" (top 5 annual peaks from the downloaded GloFAS series, red if
  above the danger level) and a map of Nepal (approximate outline, all stations, status colours, selected one
  ringed). Residents get the same map. No arrival times for other rivers: no observed flood timing to base
  them on (Bhotekoshi has 26 Aug 2026).
- Server caches river CSVs by file time (page refreshes every 1.5-5 s). Tests: peaks + station positions.

## ~07:21 — Real map of Nepal
- Feedback: hand-drawn outline looked wrong; rivers were only dots; no Nepal map on the Bhotekoshi.
- get_map.py (run once with internet): border from world-countries (ODbL), rivers from Natural Earth 1:10m
  (public domain), clipped to Nepal's frame, simplified -> web/map_data.json. Prints which named lines it found.
- Map: real border + river network; the selected river highlighted (name match; Bhotekoshi uses the corridor
  towns); approximate courses through known towns if no data. Shown for every river, Bhotekoshi included,
  with biggest past floods. Server returns an empty map (not 404) when the file is missing.
- Bug caught on render: closed rings collapsed in simplify (start == end -> zero-length "line"). Fixed; test
  now checks corners survive. River-download failure keeps the real border.

## Handover (if another agent continues)
- Run: `python server.py`; official passcode printed in the server window. `python tests/run_all.py` must pass.
- Layout: README "Layout". Design notes: docs/ARCHITECTURE.md. Facts and sources: docs/SOURCES.md.
- Conventions: every output via config.OUT_DIR (tests use temp dirs); JSON via config.write_json (atomic);
  every Claude call via claude_client.create (cap + ledger); every UI string escaped; officials-only data
  never in /api/public/state; doctor.py signatures must stay unique (it checks).

## Not built yet (say in the video as next steps)
- Real feeds: DHM gauge API, social media APIs (Meta, X, TikTok), SMS/voice gateway, Nepali voice alerts.
- More rivers (Bagmati, Narayani, Koshi, Karnali): needs probing station points + training per river.
- Detect a river blockage from Sentinel-1 radar (sees through cloud) and share data across the border.
- Retrain the forecast on DHM gauge readings instead of GloFAS simulated flow.
- Real authentication (accounts, HTTPS), audit export, multi-official approval.
- Rebuild: landslide-scar mapping to show where it's safe to rebuild.

## NEXT (you)
1. API key -> `python doctor.py --claude`.
2. Review Imja outlines in the terminal (accept 2023-10-09, 2026-10-03; reject the others) -> pictures regenerate.
3. `python server.py`, log in, Start flood, open /?as=resident in a second window, Approve and send.
4. Record per docs/DEMO_SCRIPT.md.
6. Record per docs/DEMO_SCRIPT.md; upload by 09:30.

## Open risks
- Dashboard never run in a real browser yet (tested only against a stand-in Streamlit).
- Live Claude path never run with a real key yet (request shape checked against current docs).
- Only Trishuli station probed. Devghat 15:20 comes from a travel site (consistent with Kathmandu Post).
