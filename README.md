# Sajag (सजग, "alert") — AI watches, humans decide

Disaster early-warning and response support for Nepal's Bhotekoshi–Trishuli corridor and Kathmandu Valley.
AI does the watching and the reading at a scale people can't. People make every decision that matters:
which lake outlines to trust, which alerts go out, which rescue goes first.

Built in one night for the Dartmouth "AI at 70: What must remain human?" hackathon (Oct 30–31, 2026).

## Why

- On 26 Aug 2026 an avalanche-dammed river in Tibet burst. The surge destroyed the Rasuwagadhi and
  Syaphrubesi gauges before either crossed a warning threshold; the warning reached forecasters by
  telephone. Betrawati was hit 40 minutes after the border, Devghat about 7 hours later.
- The blockage likely existed for 18–19 hours before it breached, and satellites captured the avalanche.
- At the UN in September 2026, Nepal's Prime Minister proposed a Himalayan Climate Resilience Mechanism
  to share satellite data, monitor dangerous glacial lakes and strengthen joint early warning.

Sources and their reliability: [docs/SOURCES.md](docs/SOURCES.md).

## What it does

| Phase | Question | What the AI / code does | What a person decides |
|---|---|---|---|
| Predict | Will the river cross danger level in 1–3 days? | Gradient-boosting model on 36 years of river flow + rain | Whether to issue a watch |
| Predict | Which glacial lakes are growing? | Sentinel-2 NDWI water mapping, snow/jump flags, sensitivity range | Accept or reject every lake outline |
| Predict | When will a surge reach each town? | Replays the observed 26 Aug 2026 travel times; silent-gauge alarm | Evacuation call |
| Respond | Who needs what, where? | Claude reads English / Nepali / romanized posts, merges duplicates, flags rumors | Dispatch order |
| Alerts | What do we tell people? | Claude drafts English + Nepali; every number checked against source data | Approve, edit or reject (logged) |

## Quick start (Windows PowerShell; Mac/Linux the same with `export`)

    python -m pip install -r requirements.txt
    python tests/run_all.py                    # offline, ends with ALL TESTS PASSED
    python doctor.py                           # what's ready, what to run next
    Set-Content -Path .env -Value 'ANTHROPIC_API_KEY=sk-ant-...' -Encoding ascii   # once; .env is gitignored
    python doctor.py --claude                  # one tiny real call proves the key works
    python server.py                           # the web app: opens http://localhost:8600

## The web app

- **Landing page:** "I live along the river" (resident, pick your town) or "I'm an official" (name + passcode;
  the passcode is printed in the server window, default `sajag`, change it with `SAJAG_ADMIN_PASSCODE` in `.env`).
- **Officials:** Rivers (status, river gauge, flood arrival times, map), Satellite (checked glacial-lake
  images), Social media (posts coming in and what Claude found), Alerts (draft, approve and send, decisions).
- **Residents:** no warning, or a countdown for their town, the official message (Nepali first), what to do,
  and a map with the flood moving down the river. Residents see an alert only after an official approves it.
- Open the resident view in a second window with `http://localhost:8600/?as=resident`.

## More rivers

    python add_rivers.py                  # Bagmati, Narayani, Koshi, Karnali: probe, download, train, forecast
    python add_rivers.py --only koshi_chatara

Each river becomes clickable in the app (status dot: green normal, amber watch, red danger) with its own
forecast band, its biggest past floods, and a map of Nepal with every station. Same data and caveats as the Trishuli (GloFAS modelled flow + ERA5 rain). The flood
simulation, arrival times and map are for the Bhotekoshi–Trishuli only. Restart `server.py` afterwards.

## Map of Nepal

    python get_map.py      # once, needs internet: real border + rivers -> web/map_data.json

Without it the app draws an approximate outline and approximate river courses.

## Data sources (say these in the video)

- River flow: GloFAS (Copernicus Emergency Management Service) via Open-Meteo, modelled, not gauge readings.
- Rainfall: ERA5 reanalysis via Open-Meteo.
- Glacial lakes: Sentinel-2 images from the Copernicus Browser.
- Map: border from world-countries (ODbL), rivers from Natural Earth (public domain).
- 26 Aug 2026 timeline: Spotlight Nepal, Kathmandu Post, IRDR (docs/SOURCES.md).
- Social media posts: simulated (made up for the demo).

## Flood simulation (for the demo)

Start it from the official view (Start flood) or the terminal:

    python simulate.py start              # 1 simulated minute = 2 real seconds; --speed 1 (faster) or 4 (slower)
    python simulate.py start --claude     # Claude reads the posts live (otherwise saved answers)
    python simulate.py watch / status / reset

What happens on the simulated clock (starts 08:30): 08:40 the Rasuwagadhi gauge jumps (surge detected) and
arrival times are worked out for every town; 08:41 the gauge goes silent; from 08:46 social media posts arrive
in four waves and Claude reads each wave; the official writes the alert and clicks Approve and send; the
resident screens turn red with a countdown. Towns are reached at the speeds of the real 26 Aug 2026 flood.
The 15 posts are made up (`data/sim_posts_SYNTHETIC.json`).

## Run each part

    # Predict: river forecast
    python fetch_data.py --smoke                          # 10 s check that the data API works
    python fetch_data.py --probe trishuli_betrawati       # is the point on the river?
    python fetch_data.py                                  # 1990-now (Trishuli)
    python train_forecast.py --station trishuli_betrawati # metrics + plot in outputs/
    python predict_now.py --station trishuli_betrawati    # today's risk

    # Predict: glacial lakes (Sentinel-2 B03 + B08 TIFFs in data/lakes/<lake>/, names as downloaded)
    python ndwi_lakes.py
    python ndwi_lakes.py --lake imja --accept 2023-10-09,2026-10-03 --by "Your Name"
    python ndwi_lakes.py --lake imja --reject 2019-10-05 --by "Your Name" --reason "east end cut off"

    # Predict: surge arrival times
    python surge_eta.py                        # replay 26 Aug 2026
    python surge_eta.py --satellite-hours 18   # what-if: blockage spotted when it formed

    # Respond: social media triage
    python social_parser.py --input data/sample_posts_SYNTHETIC.json --mock         # offline
    python social_parser.py --input data/sample_posts_SYNTHETIC.json --save-cache   # live Claude, saves answers
    python social_parser.py --input my_posts.txt                                    # one post per line

    # Alerts (interactive approve / edit / reject)
    python draft_alert.py --source surge
    python draft_alert.py --source forecast --station trishuli_betrawati
    python draft_alert.py --source lake        # add --mock for the offline template

Every script writes to `outputs/`. Tests write to a temp folder instead (`SAJAG_OUT`), never to `outputs/`.

## Results so far (31 Oct 2026)

- River forecast, Trishuli @ Betrawati, test 2017–2026 (never seen in training): warned before 25 of 30
  danger-level crossings, median 2 days ahead. A simple "river already high" rule warned 26 of 30; the model's
  edge is about 20% fewer false alarms (11.7 vs 14.5 days per year). On 26 Aug 2026 the rain-driven data
  shows the river *falling*: rain models cannot see avalanche or glacial-lake floods.
- Imja Tsho, checked by a person (2023 and 2026 accepted; 2019, 2021, 2025 rejected because ice or snow
  broke the outline): 1.69 -> 1.84 km² (+9%). Published trajectory: 1.35 km² in 2013, about +10% from
  2016 to 2024. The change is within our measurement uncertainty (NIR cut-off range), so it is consistent
  with the published growth rather than proof of it.
- Surge replay: Betrawati had 40 minutes, Trishuli Bazar about an hour, Devghat 6 h 40 min.
- Live Claude (Haiku 5.5, low effort): triage of 18 posts $0.0020, alert draft $0.0005. First live
  alert used Hindi spellings (बाढ़, भोटेकोसी) and a wrong negative; caught on review.

## Cost (Claude)

- One door to Claude: `claude_client.py`. Model and effort per job in `config.TASKS`:
  triage = Haiku 5.5 (medium effort), alert wording = Sonnet 5.5 (medium, better Nepali), setup check =
  Haiku (low). Prices per million tokens: Haiku $0.10 / $0.50, Sonnet $2 / $10 (input / output).
- Hard cap `CLAUDE_BUDGET_USD = 1.00`. Each call prints its model and cost; ledger in `data/claude_usage.json`.
- Measured: triage of 18 posts $0.0020 (Haiku, low effort), alert draft $0.0005 (Haiku). Expect a few
  cents per Sonnet alert draft.
- API credits are prepaid: with auto-reload off in the Console, you can never spend more than you bought.

## Safeguards

- Nothing is ever sent automatically. Alerts need a logged-in official to approve; every decision is logged
  with the AI draft, the final text and the facts the AI was given (`outputs/alert_log.jsonl`). In this demo,
  "sent" means shown in the resident view (no SMS).
- Alerts are built from river sensors and arrival times only; social media posts never go into an alert.
- Number check: any number or time in an alert that is not in the source data is flagged (Nepali digits too).
- Nepali check: Hindi-style spellings (बाढ़, कोसी, nukta letters, wrong negative forms) are flagged;
  Claude gets the Nepali place names and style rules. A Nepali speaker still reads every word.
- Posts are treated as untrusted data; embedded instructions are ignored and flagged.
- Posts the model skips go to manual review, never silently dropped. Rumors go to a "verify first" queue.
- Lake outlines: auto flags are suggestions; only human-accepted (or unflagged) scenes enter the trend.
- Every number shown carries its basis: observed vs estimated, simulated vs gauged.

More: [docs/RESPONSIBLE_AI.md](docs/RESPONSIBLE_AI.md).

## Honest limitations

- River model trained on GloFAS *simulated* discharge, not DHM gauge readings; "danger level" is the
  99th percentile of 1990–2013 flow, a stand-in for DHM's official levels.
- Rain-driven. It cannot see avalanche dams or glacial-lake bursts.
- Surge times between observed points use approximate river distances; not a hydraulic model.
- Lake areas vary with the NIR cut-off for turbid water; we report a sensitivity range.
- Social posts in the demo are synthetic (`*_SYNTHETIC.json`).
- Earthquakes cannot be predicted, by this project or anyone (USGS). Not attempted.

## Layout

    config.py          stations, dates, model ID, output folder
    fetch_data.py      Open-Meteo: GloFAS discharge + ERA5 rain (5-point box)
    features.py        features with no future leakage
    train_forecast.py  model, time split, two baselines, event + lead-time metrics, plot
    predict_now.py     live risk for one station
    ndwi_lakes.py      Sentinel-2 lake mapping, QA flags, human review, ranking
    surge_eta.py       arrival times from observed 26 Aug 2026 timeline, silent-gauge alarm
    claude_client.py   the only door to Claude: model/effort per job, spending cap, cost ledger
    social_parser.py   Claude triage: extract, validate, dedupe, rank, rumor queue, offer matching
    draft_alert.py     Claude alert drafting (EN + NE), number check, approve / edit / reject log
    server.py          web app (standard library): resident + official views, JSON API, approve-and-send
    sim.py             flood simulation engine (fast clock, gauge, post waves, flood front)
    simulate.py        start / watch / status / reset the simulation from the terminal
    add_rivers.py      add Bagmati, Narayani, Koshi, Karnali (probe, download, train, forecast)
    get_map.py         download a real map of Nepal (border + rivers) for the app
    web/               the frontend: index.html, app.js, style.css (no build step, works offline)
    doctor.py          setup check + one-call API check
    tests/             offline tests (python tests/run_all.py)
    docs/              ARCHITECTURE, RESPONSIBLE_AI, SOURCES, DEMO_SCRIPT
    JOURNAL.md         build log with times and every bug found
