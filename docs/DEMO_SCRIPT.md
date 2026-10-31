# Demo video: 2:45, due 10:00 a.m. (upload by 9:30)

The judges want three answers on screen: who it's for, what could go wrong, how it helps rather than
decides. Every line below is something our data supports. Read "Don't say" before recording.

## Shot list

| Time | Picture | Voice-over |
|---|---|---|
| 0:00–0:12 | Your footage: Kathmandu, today | "This is Kathmandu, today. Two months ago a flood from Tibet tore down the Bhotekoshi. According to our Prime Minister at the UN, at least 1,400 people died." |
| 0:12–0:30 | Terminal: `python surge_eta.py` | "The gauges at the border were destroyed before they crossed their alarm thresholds. The warning reached forecasters by telephone. Betrawati had 40 minutes. Devghat had almost seven hours." |
| 0:30–0:40 | Short, credited PM clip or a title card quoting his proposal | "At the UN he asked for shared satellite data, glacial-lake monitoring and joint early warning." |
| 0:40–0:50 | Dashboard title | "Sajag means alert. The AI watches and reads. People decide. It's for ward officials, forecasters, rescue dispatchers, and the families along the river." |
| 0:50–1:10 | Tab 1: forecast table + plot | "Using 36 years of river data, our model warned before 25 of 30 danger-level crossings it never saw in training, about two days ahead. Honestly, a simple 'river is already high' rule does almost as well; ours has 20% fewer false alarms. And the floods that kill aren't rain floods: on 26 August, the rain-based data shows the river falling." |
| 1:10–1:30 | Tab 1: Imja plot, click Accept | "So we watch the lakes from space. The satellite proposes an outline; it flags snow; a person accepts or rejects every one. Our accepted measurements are within about 5% of the growth trend in published surveys." |
| 1:30–1:40 | Tab 1: surge table, what-if 18 h | "Researchers think the 26 August blockage existed for about 18 hours. Spotting it from space would have turned 40 minutes into hours. It tells you a breach may come, not when." |
| 1:40–2:00 | Tab 2: Triage posts | "During a flood, thousands of posts arrive in English, Nepali and romanized Nepali. Claude turns 18 messy posts into 7 actions (say the number your run shows), merges the same rescue written three ways, sends a 'dam burst' rumor to be verified, and ignores a post trying to game the system. The dispatcher decides the order." |
| 2:00–2:20 | Tab 3: Draft alert, type "call 1149" in English box, see warning, Approve | "Claude drafts the alert in English and Nepali. If any number isn't in our data, it's flagged; here I typed one in. Nothing is sent until a named person approves, and every decision is logged." |
| 2:20–2:38 | Docs/RESPONSIBLE_AI.md table, or a title card | "What could go wrong: false alarms, missed floods, rumors, privacy of missing people, and communities that never post online. That's why AI suggests and people decide. It runs on a laptop and uses the smallest Claude model, only for language." |
| 2:38–2:45 | Your footage or the Himalayas | "We can't stop the mountains from moving. We can stop people from being in the way." |

## Don't say

- That it predicts or prevents earthquakes (nobody can predict them).
- That it would have prevented 26 August, or predicted it (the rain model could not; the satellite idea is a what-if).
- That the model beats existing systems or Google Flood Hub (not compared).
- "Real-time" (river data is daily) or "official alerts" (drafts for officials).
- Any casualty number without "according to the Prime Minister's speech".
- That the sample posts are real (they're synthetic; say "example posts").

## Before recording (about 20 minutes)

1. `python tests/run_all.py` then `python doctor.py --claude`.
2. With the key: `python social_parser.py --input data/sample_posts_SYNTHETIC.json --save-cache`, so triage replays offline if the Wi-Fi drops.
3. Review the Imja outlines (dashboard or `ndwi_lakes.py --accept/--reject`), then `python ndwi_lakes.py`.
4. `python surge_eta.py`, `python predict_now.py --station trishuli_betrawati`.
5. `python -m streamlit run app.py`; type your name in the sidebar; zoom the browser to 125% (Ctrl +) so text is readable.
6. Close chat apps and notifications. Record each shot separately; it's easier to re-take.

## Recording on Windows

- Xbox Game Bar: Win + Alt + R starts/stops recording the active window (browser or terminal).
- Clipchamp (built into Windows 11) to cut shots together and add voice-over.
- If live Claude fails during recording: untick "Use Claude" in the sidebar; the alert uses the template
  and triage uses the saved answers. Say so in the voice-over.

## Footage

- Your own footage: fine. Avoid lingering on identifiable people in distress.
- News or UN clips: a few seconds, with the source on screen.
