# Sajag (सजग) — AI watches, humans decide

## Setup (once)
    pip install -r requirements.txt
    python tests/run_all.py          # offline check, should end with ALL TESTS PASSED

Claude key (parser live mode only):
    Mac/Linux:  export ANTHROPIC_API_KEY=sk-ant-...
    Windows:    $env:ANTHROPIC_API_KEY="sk-ant-..."

## Phase 1 — flood forecast (run in this order)
    python fetch_data.py --smoke                          # 10 seconds, proves API works
    python fetch_data.py --probe trishuli_betrawati       # centre value should be the biggest
    python fetch_data.py                                  # Trishuli + Narayani, 1990-now (~2-5 min)
    python train_forecast.py --station trishuli_betrawati
    python predict_now.py --station trishuli_betrawati
Outputs in outputs/: metrics_*.json, plot_*.png, prediction_*.json

## Phase 2 — social media triage
    python social_parser.py --input data/sample_posts_SYNTHETIC.json --mock   # offline
    python social_parser.py --input data/sample_posts_SYNTHETIC.json          # live Claude
    python social_parser.py --input real_posts.txt --save-cache               # one post per line
Output: outputs/triage.json + printed queues.

## Honesty notes (say these in the video)
- Discharge is GloFAS model output, not DHM gauge readings. Same pipeline trains on real gauges.
- "Danger level" = 99th percentile of 1990-2013 discharge, a stand-in for DHM's official levels.
- Rain-driven model. It cannot see avalanche/GLOF floods like 26 Aug 2026 (no rain).
- Files ending _SYNTHETIC are made-up test/demo data.
