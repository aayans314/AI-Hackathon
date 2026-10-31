"""Sajag dashboard. Run:  python -m streamlit run app.py
Plain view over the scripts' outputs. Every decision (alerts, lake outlines) is made by a person here."""
import json
import os
import subprocess
import sys
import tempfile

import pandas as pd
import streamlit as st

import draft_alert as da
import ndwi_lakes as nl
import social_parser as sp
import surge_eta as se
from config import OUT_DIR, ROOT, STATIONS

st.set_page_config(page_title="Sajag", layout="wide")
LAKES_ROOT = os.environ.get("SAJAG_LAKES") or os.path.join(ROOT, "data", "lakes")
SAMPLE_POSTS = os.path.join(ROOT, "data", "sample_posts_SYNTHETIC.json")
MOCK_ANSWERS = os.path.join(ROOT, "data", "mock_responses_SYNTHETIC.json")
CACHE = os.path.join(ROOT, "data", "claude_cache.json")
ss = st.session_state


def out(name):
    return os.path.join(OUT_DIR, name)


def read_json(name):
    p = out(name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def run_script(args):
    """Run one of our scripts and show its raw output (the messy work behind the scenes)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    return r.returncode, (r.stdout + r.stderr)[-4000:]


# ---------- sidebar ----------
st.sidebar.header("Reviewer")
reviewer = st.sidebar.text_input("Your name (recorded with every decision)", value=ss.get("reviewer", ""))
ss["reviewer"] = reviewer
has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
use_claude = st.sidebar.checkbox("Use Claude", value=has_key)
if use_claude and not has_key:
    st.sidebar.warning("ANTHROPIC_API_KEY is not set. Set it and restart, or untick this box.")
st.sidebar.caption("Without Claude, alerts use a fixed template and triage uses saved answers.")

st.title("Sajag: AI watches, humans decide")
tab_predict, tab_respond, tab_alerts, tab_rebuild = st.tabs(
    ["1. Predict", "2. Respond", "3. Approve alerts", "4. Rebuild"])

# ---------- 1. PREDICT ----------
with tab_predict:
    st.header("River forecast (next 3 days)")
    stations = [k for k in STATIONS if os.path.exists(out(f"model_{k}.joblib"))]
    if not stations:
        st.info("No trained model yet. Run: python fetch_data.py --stations trishuli_betrawati, "
                "then python train_forecast.py --station trishuli_betrawati")
    else:
        station = st.selectbox("Station", stations, format_func=lambda k: STATIONS[k]["name"])
        if st.button("Refresh today's risk"):
            with st.spinner("Fetching latest river and rain data..."):
                code, log = run_script(["predict_now.py", "--station", station])
            st.code(log)
        pred = read_json(f"prediction_{station}.json")
        if pred:
            c1, c2, c3 = st.columns(3)
            c1.metric("Status", pred["status"])
            c2.metric("Risk of crossing danger level", "n/a" if pred["probability"] is None
                      else f"{pred['probability'] * 100:.0f}%")
            c3.metric("Discharge vs danger level", f"{pred['discharge_m3s']:.0f} / {pred['danger_level_m3s']:.0f} m3/s")
            st.caption(f"For {pred['date']} (river data lags a day). Alert level: "
                       f"{pred.get('alert_threshold', 0) * 100:.0f}%.")
        m = read_json(f"metrics_{station}.json")
        if m:
            rows = []
            for key, label in (("model", "ML model"), ("persistence", "Rule: river already high"),
                               ("baseline", "Rule: heavy 3-day rain")):
                ev = m.get(f"{key}_events")
                fa = m.get(f"{key}_false_alarm_days_per_year")
                if ev:
                    rows.append({"method": label, "danger crossings warned": f"{ev['warned']} of {ev['total']}",
                                 "first surge of season warned": f"{ev.get('first_of_season_warned', '?')} of "
                                                                 f"{ev.get('first_of_season_total', '?')}",
                                 "false-alarm days per year": None if fa is None else round(fa, 1)})
            st.subheader(f"Tested on {m['test_period']} (never seen in training)")
            st.dataframe(pd.DataFrame(rows))
            st.caption("Trained on simulated river flow (GloFAS), not gauge readings. "
                       "Rain-based: it cannot see avalanche or glacial-lake floods like 26 Aug 2026.")
        if os.path.exists(out(f"plot_{station}.png")):
            st.image(out(f"plot_{station}.png"))

    st.header("Glacial lakes (satellite)")
    lakes = read_json("lakes_summary.json")
    if not lakes:
        st.info("No lake results yet. Put Sentinel-2 B03/B08 TIFFs in data/lakes/<lake>/ and run: python ndwi_lakes.py")
    else:
        for r in lakes["ranking"]:
            name = r["lake"]
            st.subheader(name)
            if os.path.exists(out(f"lake_{name}.png")):
                st.image(out(f"lake_{name}.png"))
            scenes = [s for s in lakes["scenes"] if s["lake"] == name]
            st.dataframe(pd.DataFrame([{
                "date": s["date"], "area km2": s["area_km2"],
                "sensitivity range": f"{s['area_range_km2'][0]:.2f}-{s['area_range_km2'][1]:.2f}",
                "auto flags": ", ".join(s.get("auto_flags") or []) or "none",
                "human decision": (f"{s['human']['decision']} ({s['human']['by']})" if s.get("human") else "not reviewed"),
                "used in trend": s.get("used")} for s in scenes]))
            if r.get("trend_pct_per_year") is not None:
                st.write(f"Trend {r['trend_pct_per_year']:+.1f}% per year from {r['first']} to {r['last']}, "
                         f"{len(r['scenes_used'])} scenes, "
                         f"{'human-reviewed' if r.get('human_reviewed') else 'not human-reviewed yet'}. "
                         f"Change {'is' if r.get('change_beyond_uncertainty') else 'is not'} larger than "
                         f"the cut-off sensitivity.")
            folder = os.path.join(LAKES_ROOT, name)
            if os.path.isdir(folder):
                pick = st.multiselect("Scenes to decide on (compare the yellow outline with the true-colour image)",
                                      [s["date"] for s in scenes], key=f"pick_{name}")
                reason = st.text_input("Reason", key=f"reason_{name}")
                c1, c2 = st.columns(2)
                acc = c1.button("Accept outlines", key=f"acc_{name}")
                rej = c2.button("Reject outlines", key=f"rej_{name}")
                if (acc or rej) and not pick:
                    st.warning("Pick at least one scene first.")
                elif (acc or rej) and not reviewer:
                    st.warning("Enter your name in the sidebar first. Every decision is recorded with a name.")
                elif acc or rej:
                    dec = "accept" if acc else "reject"
                    nl.save_review(folder, pick, dec, reviewer, reason or (
                        "outline follows the whole shoreline" if acc else "outline misses part of the lake or leaks"))
                    with st.spinner("Recomputing lake areas..."):
                        code, log = run_script(["ndwi_lakes.py", "--root", LAKES_ROOT])
                    st.success(f"{dec.capitalize()}ed {', '.join(pick)} as {reviewer}. Reload the page to see the new trend.")
                    st.code(log)

    st.header("Surge arrival times (26 Aug 2026 replay)")
    places = [p for p, _, _ in se.CHECKPOINTS]
    c1, c2, c3 = st.columns(3)
    at = c1.selectbox("Surge detected at", places)
    t = c2.text_input("Time (HH:MM)", value="08:40")
    sat = c3.number_input("What-if: hours earlier from satellite", min_value=0.0, max_value=48.0, value=0.0, step=1.0)
    try:
        eta = se.eta_table(at, t, sat)
        df = pd.DataFrame(eta)
        df["warning"] = df["warning_min"].map(lambda m: f"{m // 60}h{m % 60:02d}m")
        cols = ["place", "river_km", "eta", "warning", "basis"]
        if sat:
            df["warning if blockage seen from space"] = df["warning_if_satellite_min"].map(
                lambda m: f"{m // 60}h{m % 60:02d}m")
            cols.append("warning if blockage seen from space")
        st.dataframe(df[cols])
        json.dump({"detected_at": at, "time": t, "satellite_hours": sat, "rows": eta},
                  open(out("surge_eta.json"), "w"), indent=2)
        st.caption("Only 'observed 26 Aug' rows are real times. Others use approximate river km. "
                   "The satellite what-if warns that a breach may come, not when.")
    except (ValueError, SystemExit) as e:
        st.error(f"Could not compute arrival times: {e}. Use a time like 08:40.")
    chk = se.silent_station_check(["08:40"], now="09:15")
    st.write(f"Rasuwagadhi gauge last reported {chk['last_report']} and was silent {chk['silent_min']} min by 09:15: "
             f"{'ALARM, a gauge that goes silent in a flood is itself a warning' if chk['alarm'] else 'ok'}.")

# ---------- 2. RESPOND ----------
with tab_respond:
    st.header("Social media triage")
    st.caption("Claude reads messy posts (English, Nepali, romanized Nepali) and sorts them. A dispatcher decides.")
    up = st.file_uploader("Posts file (.txt one per line, .json or .csv). Leave empty to use the sample posts.",
                          type=["txt", "json", "csv"])
    if st.button("Triage posts"):
        if up is not None:
            path = os.path.join(tempfile.mkdtemp(), up.name)
            open(path, "wb").write(up.getvalue())
        else:
            path = SAMPLE_POSTS
        posts = sp.load_posts(path)
        mock = None
        if not use_claude:
            ids = {p["id"] for p in posts}
            for cand in (CACHE, MOCK_ANSWERS):
                if os.path.exists(cand) and ids <= {r["post_id"] for r in json.load(open(cand, encoding="utf-8"))}:
                    mock = cand
                    break
        if not use_claude and mock is None:
            st.error("No saved answers for these posts. Tick 'Use Claude' in the sidebar, or use the sample posts.")
        else:
            try:
                with st.spinner("Reading posts..."):
                    raw = sp.extract(posts, mock_path=mock,
                                     cache_path=CACHE if (mock is None and path == SAMPLE_POSTS) else None)
                reports = sp.attach(posts, raw)
                ss["triage"] = {"q": sp.build_queues(reports), "n": len(posts),
                                "source": "Claude" if mock is None else f"saved answers ({os.path.basename(mock)})"}
            except Exception as e:  # network/key problems: say what to do
                st.error(f"Triage failed ({type(e).__name__}: {e}). Check the API key, or untick 'Use Claude'.")
    tr = ss.get("triage")
    if tr:
        q = tr["q"]
        st.write(f"{tr['n']} posts became {len(q['action_queue'])} action items. Source: {tr['source']}.")
        st.subheader("Action queue (suggested order, the dispatcher decides)")
        st.dataframe(pd.DataFrame([{
            "rank": i + 1, "urgency": c["urgency"], "need": c["category"], "place": c["location"],
            "people": c["people_count"], "households": c["households"], "vulnerable": ", ".join(c["vulnerable"]),
            "reports merged": c["n_reports"], "posts": ", ".join(c["post_ids"]), "summary": c["summary"],
            "why": c["why"]} for i, c in enumerate(q["action_queue"])]))
        st.subheader("Verify before acting (possible rumors)")
        st.dataframe(pd.DataFrame([{"posts": ", ".join(c["post_ids"]), "risk": c["rumor_risk"],
                                    "summary": c["summary"], "why flagged": c["reports"][0].get("rumor_reason")}
                                   for c in q["verify_first"]]))
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Missing persons (volunteers follow up)")
            st.dataframe(pd.DataFrame([{"post": r["post_id"], "place": r["location_normalized"],
                                        "summary": r["summary_en"]} for r in q["missing_persons"]]))
        with c2:
            st.subheader("Offers of help and suggested matches")
            st.dataframe(pd.DataFrame([{"post": r["post_id"], "offer": r["summary_en"],
                                        "suggested matches": ", ".join(r.get("suggested_matches", []))}
                                       for r in q["offers_of_help"]]))
        with st.expander("Official updates and ignored posts"):
            st.write([r["summary_en"] for r in q["official_updates"]])
            st.write([f"{r['post_id']}: {r['urgency_reason']}" for r in q["ignored"]])

# ---------- 3. APPROVE ALERTS ----------
with tab_alerts:
    st.header("Alerts: AI drafts, a person decides")
    src = st.selectbox("Draft from", ["surge", "forecast", "lake"],
                       format_func={"surge": "Surge arrival times", "forecast": "River forecast",
                                    "lake": "Glacial lake growth (for monitoring teams)"}.get)
    fstation = next(iter(STATIONS))
    if src == "forecast":
        fstation = st.selectbox("Forecast station", list(STATIONS), format_func=lambda k: STATIONS[k]["name"])
    if st.button("Draft alert"):
        try:
            facts = {"surge": da.facts_surge, "lake": da.facts_lake}.get(src, lambda: da.facts_forecast(fstation))()
            draft = None
            if use_claude:
                with st.spinner("Claude is drafting..."):
                    try:
                        draft = da.claude_draft(facts)
                    except Exception as e:
                        st.warning(f"Claude unavailable ({type(e).__name__}). Using the template.")
            draft = dict(draft or da.template_draft(facts), _source="claude" if draft else "template")
            ss["alert"] = {"facts": facts, "draft": draft, "n": ss.get("alert", {}).get("n", 0) + 1}
        except SystemExit as e:
            st.error(str(e))
    al = ss.get("alert")
    if al:
        d, n = al["draft"], al["n"]
        st.write(f"Severity: {d.get('severity')}. Audience: {d.get('audience')}. Drafted by: {d['_source']}.")
        en = st.text_area("English (edit if needed)", value=d.get("english", ""), key=f"en_{n}", height=110)
        ne = st.text_area("Nepali (edit if needed)", value=d.get("nepali", ""), key=f"ne_{n}", height=110)
        st.caption(f"Uncertainty: {d.get('uncertainty')}")
        flags = da.unverified_numbers({"english": en, "nepali": ne}, al["facts"])
        if flags:
            st.warning(f"These numbers are not in the source data: {', '.join(flags)}. Check them before approving.")
        else:
            st.success("Every number in the text matches the source data.")
        with st.expander("What the AI was given"):
            st.json(al["facts"])
        reason = st.text_input("Reason (needed to reject)", key=f"why_{n}")
        c1, c2 = st.columns(2)
        if c1.button("Approve and log", key=f"ok_{n}"):
            if not reviewer:
                st.warning("Enter your name in the sidebar first.")
            else:
                edited = en != d.get("english") or ne != d.get("nepali")
                e = da.review(d, al["facts"], flags, decision="edit" if edited else "approve", reviewer=reviewer,
                              edits={"english": en, "nepali": ne} if edited else None)
                st.success(f"Approved by {reviewer}{' with edits' if edited else ''}. Logged. Not sent (demo).")
        if c2.button("Reject", key=f"no_{n}"):
            if not reviewer or not reason:
                st.warning("Enter your name in the sidebar and a reason first.")
            else:
                da.review(d, al["facts"], flags, decision="reject", reviewer=reviewer, edits={"reason": reason})
                st.info(f"Rejected by {reviewer}. Logged. Nothing sent.")
    if os.path.exists(out("alert_log.jsonl")):
        logs = [json.loads(l) for l in open(out("alert_log.jsonl"), encoding="utf-8") if l.strip()]
        st.subheader("Decision log")
        st.dataframe(pd.DataFrame([{"time": e["time"], "decision": e["decision"], "reviewer": e["reviewer"],
                                    "type": e["facts"].get("type"), "drafted by": e["ai_draft"].get("_source"),
                                    "edited": e["final"].get("english") != e["ai_draft"].get("english"),
                                    "numbers not in source": ", ".join(e["unverified_numbers"]) or "none",
                                    "sent": e["sent"]} for e in reversed(logs)]))

# ---------- 4. REBUILD ----------
with tab_rebuild:
    st.header("Rebuild (vision, not built)")
    st.write("After a flood, families often rebuild on the same land, and the next monsoon repeats the loss. "
             "The same satellite engine can map new landslide scars (vegetation loss) and flood extent, so a "
             "family can see the risk for their plot in plain Nepali. Whether to move stays their decision, "
             "with a geologist's survey.")
    st.write("The data gathered to save lives can also become evidence for climate-finance claims, "
             "which Nepal's Prime Minister asked for at the UN in September 2026.")
