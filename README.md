# Sajag (सजग)

[Watch the walkthrough](https://youtu.be/ZBMVM6sMS1M) · Solo project for Dartmouth’s AI at 70 Hackathon, October 2026

I defined the concept and requirements for Sajag and directed coding agents through prompts during a roughly 12-hour overnight build. The agents generated the implementation. The prototype simulates flood warnings and rescue coordination in Nepal. Open two windows to follow an alert from a local official’s dashboard to a resident’s screen. All alerts stay inside the demo.

The satellite feature missed some lakes during development. Review the outlines manually. The figures below describe the prototype’s historical simulation and have not been independently validated.

## How did the forecast compare with a simple rule?

The evaluation uses modeled river flow at Betrawati from 2017 through 2026. The 99th percentile of the training period’s flow serves as a proxy for a danger level.

| Method | Crossings flagged in advance | False-alarm days per year |
| --- | ---: | ---: |
| High-water rule | 26 of 30 | 14.5 |
| Gradient boosting | 25 of 30 | 11.7 |

The model gave a median of two days’ warning for the crossings it caught. It cut false alarms by 2.8 days a year and missed one additional crossing. These results come from a historical simulation using GloFAS estimates. The prototype has not been validated for emergency use.

## Try it yourself (about 5 minutes)

You need Python 3.11 or newer. No API key is needed.

Clone or download this repository, then run these from its folder (on Mac or Linux, use `python3`):

```
python -m pip install -r requirements.txt
python server.py
```

Your browser opens http://localhost:8600. Then:

1. Click **I'm an official**. Enter any name and the passcode `sajag` (it is also printed in the terminal).
2. Open a second browser window at http://localhost:8600/?as=resident and choose **Betrawati**.
3. In the official window, click **Start flood** (top right). On the simulated clock, the border river gauge spikes at 08:40 and goes silent, and posts start arriving at 08:46.
4. Open **Social media** to watch the posts get sorted. Click **Mark sent** on a rescue.
5. Open **Alerts**, click **Write draft**, then **Approve and send**. The resident window turns red with a countdown for Betrawati.
6. Click **Reset** to run it again.

Without an API key, the Claude steps use saved answers and standard wording, so the demo works offline. To use Claude live, create a file named `.env` containing `ANTHROPIC_API_KEY=sk-ant-...`, restart the server, and tick "Claude reads posts" or "Claude writes it".

The repository includes the downloaded river data, trained models, forecasts and checked satellite images, so every page works offline. To download fresh river data (needs internet, a few minutes):

```
python fetch_data.py
python train_forecast.py --station trishuli_betrawati
python predict_now.py --station trishuli_betrawati
python add_rivers.py        # Bagmati, Narayani, Koshi, Karnali
python get_map.py           # Nepal's border and rivers
```

Rerunning the lake analysis needs the Sentinel-2 images, which are too large for the repository; see "Glacial lakes" below. To check your setup: `python doctor.py`. To run the tests (offline): `python tests/run_all.py`.

## The three questions

### Who is it for, and why do they need it?

It is for district emergency officials, flood forecasters and rescue dispatchers in Nepal, and for the families who live along its rivers. I started with the Bhotekoshi–Trishuli, from the Tibet border down to Devghat.

On 26 August 2026, an ice-and-rock avalanche likely dammed the river in Tibet for 18–19 hours. When the blockage burst, the surge destroyed the Rasuwagadhi and Syaphrubesi river gauges before either crossed its alarm threshold, and the warning reached forecasters by telephone. The flood reached Betrawati 40 minutes after crossing the border. According to Nepal's Prime Minister, speaking at the UN in September, at least 1,400 people died and more than 6,000 were missing.

The warning signs were there: on satellite images, in river data and in people's posts. No one can watch all of it, all the time, and turn it into a decision and a clear message fast enough. That is the gap Sajag works on.

### What could go wrong, and what can the prototype do about it?

| Risk | Design response |
|---|---|
| A false alarm, and people stop trusting warnings | No alert goes out until an official approves it. I report the model's false alarms alongside its hits (see Results). |
| A missed flood | The model can miss floods caused by avalanches or glacial lakes. The demo also tracks lake growth and flags when a gauge falls silent. |
| The AI puts a wrong number or time in an alert | Every number in a draft is checked against the source data and flagged if it is not there. |
| Poor Nepali in an alert | Hindi-style spellings are flagged automatically, and a Nepali speaker reads every alert before it is approved. |
| A rumor sends rescuers to the wrong place | Unconfirmed claims go to a "Check before acting" list, never to the rescue list. Social media is never used to write alerts. |
| Someone plants instructions in a post | Posts are treated as data, not instructions. Attempts are ignored and flagged. |
| Privacy of the people in posts | Only public posts are read; private chats never are. Missing-person reports go to a separate list for officials only. |
| People who are not online are missed | The rescue list is a suggestion, not the whole picture. Phone calls and field reports must stay a parallel channel, and SMS and voice alerts remain future work. |
| A wrong lake outline | A person reviews the satellite outlines. Flagged ones count only if accepted, and any outline can be rejected. |

### How does it help people rather than decide for them?

The AI does the work people cannot do at scale: checking glacial lakes on every satellite pass, forecasting rivers every day, and reading thousands of posts in English, Nepali and romanized Nepali. Every decision that matters stays with a person:

- An official approves, edits or rejects every alert. Residents see nothing until then.
- A dispatcher decides which rescue goes first. Claude only sorts the posts and flags rumors.
- A person decides which lake outlines to trust.

Each decision is logged with the AI's draft, the final text and the name of the person who made it.

## What it does

The app has two views. **Officials** see the data and make the decisions. **Residents** see only what they need: whether there is a warning for their town, the official message (Nepali first), what to do, and a map.

| Part | What the code does | What a person decides |
|---|---|---|
| River forecast | Predicts whether a river will cross its danger level in the next 3 days | Whether to issue a watch |
| Glacial lakes | Outlines lakes on satellite images and measures their area each year | Which outlines to trust |
| Flood arrival | Works out when a surge will reach each town | Who to evacuate |
| Social media | Claude sorts public posts into who needs help, where | Which rescue goes first |
| Alerts | Claude drafts the message in Nepali and English from sensor data | Approve, edit or reject |

## How it works

**River forecast.** For each river, `fetch_data.py` downloads daily river flow from GloFAS, the global flood model of the Copernicus Emergency Management Service, and daily rainfall (ERA5-family reanalysis) averaged over five points around the station, both through Open-Meteo. The flow is modelled, not measured by a gauge. A gradient-boosting model (`train_forecast.py`) learns one question: will the river cross its danger level in the next three days? It uses today's flow, how fast the flow is changing, recent rainfall and the season. The danger level is the top 1% of 1990–2013 flows, a stand-in for the official levels of Nepal's Department of Hydrology and Meteorology, which are not available to me. The data is split by time: trained on 1990–2013, warning threshold tuned on 2014–2016, tested on 2017–2026. `add_rivers.py` repeats this for other rivers, first checking that the chosen point lies on the main river.

**Glacial lakes.** I downloaded Sentinel-2 images of Imja Lake for October 2019, 2021, 2023, 2025 and 2026 from the Copernicus Browser: the green band (B03), the near-infrared band (B08) and a true-colour image. Water reflects green light but absorbs near-infrared, so the water index NDWI = (green − NIR) / (green + NIR) outlines the lake (`ndwi_lakes.py`). The code fills holes left by floating ice, flags images where snow touches the shore or the area jumps, and reports a range for how much the area depends on the cut-off. A person then accepts or rejects each year. Once a lake is reviewed, only accepted years count. To rerun it, put the downloaded TIFFs in `data/lakes/imja/`.

**Flood arrival times.** `surge_eta.py` replays the observed times of the 26 August flood (border 08:40, Syaphrubesi 08:50, Betrawati 09:20, Devghat 15:20). Times between those towns are estimated from river distance and marked as estimates.

**Social media.** Claude Haiku 5.5 reads each post and returns structured fields: what is needed, where, for how many people, how urgent it is, and how likely it is to be a rumor. The code validates every answer, merges duplicates about the same place and need, ranks the results, and matches offers of help to needs (`social_parser.py`).

**Alerts.** Claude Sonnet 5.5 drafts the alert in English and Nepali using only sensor-based facts (`draft_alert.py`). The code then checks every number against those facts and flags Hindi-style Nepali spellings. In this demo, "sent" means the alert appears in the resident view; no SMS is sent.

**Simulation.** `sim.py` runs a surge on a fast clock (one simulated minute takes two real seconds) so the whole chain can be shown in a few minutes. You can also run it from the terminal: `python simulate.py start`, then `watch`, `status` or `reset`.

## Results

- **Trishuli at Betrawati, tested on 2017–2026 (years never seen in training):** warned before 25 of 30 danger-level crossings, a median of 2 days ahead. A simple "river is already high" rule warned before 26 of 30, so the model's real advantage is about 20% fewer false alarms (11.7 days a year against 14.5).
- **Bagmati, same method:** warned before 18 of 23.
- **26 August 2026:** the rain-driven data shows the river falling that morning. This is why the river model alone is not enough.
- **Imja Lake:** after review (2023 and 2026 accepted; 2019, 2021 and 2025 rejected because snow or ice broke the outline), the area grew from 1.69 to 1.84 km². Published studies report 1.35 km² in 2013 and about 10% growth from 2016 to 2024. The measured change falls within the uncertainty of the lake outlines, so these two images alone cannot establish a trend.
- **Arrival replay:** Betrawati had 40 minutes after the border, Trishuli Bazar about an hour, Devghat 6 hours 40 minutes.
- **Cost:** sorting 18 posts with Claude Haiku cost $0.002, and one alert draft with Claude Sonnet cost about $0.008. A hard $1 cap is built in (`claude_client.py`), and my total API spend while building was a few cents.

## Limitations

- The river model learns from GloFAS modelled flow, not from gauge readings. Retraining on the Department of Hydrology and Meteorology's gauge data is the most important next step.
- It is driven by weather, so it cannot see glacial-lake or avalanche floods.
- Rainfall came from Open-Meteo's default blend (ERA5, ERA5-Land and, for recent years, ECMWF IFS), so early and recent years may differ slightly. Pinning the download to ERA5 and retraining would fix this.
- Arrival times between observed towns are estimates from river distance, not a hydraulic model.
- The satellite check covers one lake so far, and clouds can block some passes.
- All social media posts in the demo are made up (files ending in `_SYNTHETIC.json`), and so is the simulated gauge.
- The official login is a demo passcode, not real security.

## What's next

Real gauge data, SMS and voice alerts, radar satellites (Sentinel-1) that see through cloud, more glacial lakes, and the cross-border data sharing that Nepal's Prime Minister proposed at the UN.

## Data sources and credits

- River flow: [GloFAS](https://open-meteo.com/en/docs/flood-api), Copernicus Emergency Management Service, via the Open-Meteo Flood API.
- Rainfall: [ERA5-family reanalysis](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels-timeseries?tab=overview), ECMWF / Copernicus Climate Change Service, via the [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) (CC BY 4.0).
- Satellite images: Sentinel-2, Copernicus / ESA, downloaded from the [Copernicus Browser](https://browser.dataspace.copernicus.eu).
- Map: border from world-countries (mledoze/countries, ODbL); rivers from Natural Earth (public domain).
- 26 August 2026 timeline: [Spotlight Nepal](https://www.spotlightnepal.com/2026/08/28/bhotekoshi-flood-warning-came-telephone/); [Kathmandu Post](https://kathmandupost.com/national/2026/08/27/how-the-bhotekoshi-flood-unfolded-over-10-hours); [IRDR](https://irdrinternational.org/knowledge_pool/publications/142) for the 18–19 hour blockage.
- Prime Minister's UN address, 24 September 2026, as reported by [ShareSansar](https://www.sharesansar.com/newsdetail/pm-balen-shah-urges-global-climate-action-at-unga-calls-for-himalayan-climate-resilience-mechanism-2026-09-25) and [Kathmandu Post](https://kathmandupost.com/national/2026/09/26/shah-returns-from-unga-after-putting-climate-crisis-at-centre-of-nepal-s-global-pitch).
- Imja Lake area: [Thakuri, Salerno, Bolch et al.](https://research-portal.st-andrews.ac.uk/en/publications/factors-controlling-the-accelerated-expansion-of-imja-lake-mount-/), Annals of Glaciology; [Somos-Valenzuela et al. 2014](https://tc.copernicus.org/articles/8/1661/2014/tc-8-1661-2014.pdf), The Cryosphere; [Bista Sapkota et al.](https://fig.net/resources/proceedings/fig_proceedings/fig2026/papers/ts03c/TS03C_bista_sapkota_et_al_13634_abs.pdf), FIG Working Week 2026.

## Project layout

```
server.py          web app (Python standard library): official and resident views, JSON API
web/               frontend: index.html, app.js, style.css (no build step, works offline)
sim.py             flood simulation engine; simulate.py runs it from the terminal
fetch_data.py      GloFAS river flow and rainfall from Open-Meteo
features.py        model inputs, with no future data leaking in
train_forecast.py  model, time split, baselines, metrics
predict_now.py     today's forecast for one station
add_rivers.py      adds Bagmati, Narayani, Koshi and Karnali
ndwi_lakes.py      Sentinel-2 lake mapping, quality flags, human review
surge_eta.py       arrival times from the 26 August 2026 timeline
social_parser.py   Claude sorting of posts: validate, merge, rank, flag rumors
draft_alert.py     Claude alert drafts with number and Nepali checks
claude_client.py   the only path to Claude: model per task, spending cap, cost log
get_map.py         downloads Nepal's border and rivers for the map
doctor.py          setup check
tests/             offline tests: python tests/run_all.py
JOURNAL.md         build log, including every bug I found
```
