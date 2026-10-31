"""Draft a public alert (English + Nepali) from Sajag outputs. A human approves, edits or rejects.
Nothing is ever sent automatically. Every number in the draft is checked against the source data.

Usage:
  python draft_alert.py --source surge                      # from outputs/surge_eta.json
  python draft_alert.py --source forecast --station trishuli_betrawati
  python draft_alert.py --source lake                       # advisory for monitoring teams
  add --mock to use the built-in template instead of Claude (offline / fallback)
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

import claude_client
from config import CLAUDE_MODEL, OUT_DIR, STATIONS

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = OUT_DIR
NE_PLACES = {"Rasuwagadhi (border)": "रसुवागढी", "Timure": "टिमुरे", "Syaphrubesi": "स्याफ्रुबेसी",
             "Betrawati": "बेत्रावती", "Trishuli Bazar": "त्रिशूली बजार", "Galchhi": "गल्छी",
             "Malekhu": "मलेखु", "Muglin": "मुग्लिन", "Devghat": "देवघाट"}
NE_LAKES = {"imja": "इम्जा", "tsho_rolpa": "छो रोल्पा"}
NE_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _utf8_stdout():
    """Windows consoles/pipes default to cp1252, which cannot print Nepali."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


_utf8_stdout()

SYSTEM = """You draft disaster alerts for Nepal for a human official to review. Use ONLY the facts given.
Never add numbers, times, places, phone numbers or claims that are not in the facts.
Plain language, short (each message under 320 characters), calm and specific: what, where, when, what to do.
Say the uncertainty honestly. Nepali must be natural, standard Nepali (not Hindi), short sentences:
- spell बाढी (never बाढ़), भोटेकोशी (never भोटेकोसी); no nukta letters (ड़ ढ़ क़ ज़ फ़)
- negative commands: "पार नगर्नुहोस्", "नदीमा नपस्नुहोस्"; say "अग्लो ठाउँ", not "उच्च ठाउँ"
- use the Nepali place names given in the facts exactly
- tone example: "तुरुन्तै नदी किनारबाट टाढा अग्लो ठाउँमा जानुहोस्। पुल पार नगर्नुहोस्।"
End both messages by noting it is a draft awaiting official confirmation. Call write_alert once."""

TOOL = {"name": "write_alert", "description": "Return the alert draft.",
        "input_schema": {"type": "object", "properties": {
            "severity": {"type": "string", "enum": ["advisory", "watch", "warning", "evacuate"]},
            "audience": {"type": "string"},
            "english": {"type": "string"},
            "nepali": {"type": "string"},
            "uncertainty": {"type": "string"}},
            "required": ["severity", "audience", "english", "nepali", "uncertainty"]}}


# ---------- facts (only what our own outputs say) ----------
def load(name):
    path = os.path.join(OUT, name)
    if not os.path.exists(path):
        raise SystemExit(f"Missing {path}. Run the step that creates it first.")
    return json.load(open(path, encoding="utf-8"))


def facts_surge():
    d = load("surge_eta.json")
    nxt = [r for r in d["rows"] if r["warning_min"] > 0][:4]
    return {"type": "surge", "river": "Bhotekoshi-Trishuli", "river_ne": "भोटेकोशी-त्रिशूली",
            "detected_at": d["detected_at"], "detected_at_ne": NE_PLACES.get(d["detected_at"], d["detected_at"]),
            "detected_time": d["time"],
            "expected": [{"place": r["place"], "place_ne": NE_PLACES.get(r["place"], r["place"]), "eta": r["eta"],
                          "minutes_from_now": r["warning_min"]} for r in nxt],
            "basis": "arrival times re-use how fast the 26 Aug 2026 surge travelled; they are estimates"}


def facts_forecast(station):
    d = load(f"prediction_{station}.json")
    return {"type": "forecast", "station": d.get("station", station), "date": d["date"],
            "status": d["status"], "risk_percent": None if d["probability"] is None else round(d["probability"] * 100),
            "alert_threshold_percent": round(d.get("alert_threshold", 0) * 100),
            "horizon_days": d["horizon_days"], "discharge_m3s": d["discharge_m3s"],
            "danger_level_m3s": d["danger_level_m3s"], "rain_last_3d_mm": d["rain_last_3d_mm"],
            "basis": "ML model on simulated river data; catches about 25 of 30 past danger crossings, "
                     "cannot see avalanche or glacial-lake floods"}


def facts_lake():
    d = load("lakes_summary.json")
    top = [r for r in d["ranking"] if r.get("trend_pct_per_year") is not None][:3]
    if not top:
        raise SystemExit("No lake with 2+ valid scenes yet. Run ndwi_lakes.py first.")
    return {"type": "lake", "lakes": [{"lake": r["lake"], "first": r["first"], "last": r["last"],
                                       "area_first_km2": round(r["area_first_km2"], 2),
                                       "area_last_km2": round(r["area_last_km2"], 2),
                                       "change_percent": round(r["change_pct"]),
                                       "trend_percent_per_year": round(r["trend_pct_per_year"], 1)} for r in top],
            "basis": "NDWI water area from Sentinel-2; growth does not mean a burst is imminent"}


# ---------- drafting ----------
def template_draft(f):
    """Offline fallback. Fixed wording, facts filled in."""
    if f["type"] == "surge":
        en_list = ", ".join(f"{x['place']} ~{x['eta']}" for x in f["expected"])
        ne_list = ", ".join(f"{NE_PLACES.get(x['place'], x['place'])} ~{x['eta']}" for x in f["expected"])
        return {"severity": "evacuate", "audience": "people along the Bhotekoshi-Trishuli",
                "english": f"URGENT: flood surge on the Bhotekoshi-Trishuli. Expected around: {en_list}. "
                           f"Move to high ground away from the river now. Do not cross bridges. "
                           f"Draft, awaiting official confirmation.",
                "nepali": f"अत्यावश्यक: भोटेकोशी-त्रिशूलीमा बाढी आउँदैछ। करिब पुग्ने समय: {ne_list}। "
                          f"तुरुन्तै नदी किनारबाट टाढा अग्लो ठाउँमा जानुहोस्। पुल नतर्नुहोस्। "
                          f"यो मस्यौदा हो, आधिकारिक पुष्टि बाँकी छ।",
                "uncertainty": "Arrival times are estimates from the 26 Aug 2026 surge speed."}
    if f["type"] == "forecast":
        if f["status"] == "NORMAL":
            return {"severity": "advisory", "audience": "forecasters (internal)",
                    "english": f"No public alert: {f['station']} risk {f['risk_percent']}% is below the "
                               f"{f['alert_threshold_percent']}% alert level. Draft, awaiting official confirmation.",
                    "nepali": f"सार्वजनिक सूचना आवश्यक छैन: जोखिम {f['risk_percent']}% छ, सतर्कता तह "
                              f"{f['alert_threshold_percent']}% भन्दा कम। यो मस्यौदा हो, आधिकारिक पुष्टि बाँकी छ।",
                    "uncertainty": f["basis"]}
        return {"severity": "watch", "audience": f"people near the {f['station']}",
                "english": f"Flood watch: {f['station']} may rise above danger level in the next "
                           f"{f['horizon_days']} days (model risk {f['risk_percent']}%). Keep away from riverbanks "
                           f"and follow official updates. Draft, awaiting official confirmation.",
                "nepali": f"बाढी सतर्कता: आगामी {f['horizon_days']} दिनभित्र नदी खतराको तह नाघ्न सक्छ "
                          f"(मोडेल जोखिम {f['risk_percent']}%)। नदी किनारमा नजानुहोस् र आधिकारिक सूचना पालना "
                          f"गर्नुहोस्। यो मस्यौदा हो, आधिकारिक पुष्टि बाँकी छ।",
                "uncertainty": f["basis"]}
    top = f["lakes"][0]
    ne = NE_LAKES.get(top["lake"], top["lake"])
    return {"severity": "advisory", "audience": "glacial-lake monitoring teams",
            "english": f"Monitoring advisory: {top['lake']} lake area grew {top['change_percent']}% "
                       f"({top['area_first_km2']} to {top['area_last_km2']} km2, {top['first']} to {top['last']}). "
                       f"Prioritise inspection and sensors. Draft, awaiting official confirmation.",
            "nepali": f"निगरानी सूचना: {ne} हिमतालको क्षेत्रफल {top['first']} देखि {top['last']} सम्म "
                      f"{top['change_percent']}% ले बढेको देखिन्छ। जाँच र सेन्सरमा प्राथमिकता दिनुहोस्। "
                      f"यो मस्यौदा हो, आधिकारिक पुष्टि बाँकी छ।",
            "uncertainty": f["basis"]}


def claude_draft(f, client=None):
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    msg = "Facts (JSON):\n" + json.dumps(f, ensure_ascii=False, indent=1)
    for _ in range(2):
        resp = claude_client.create(client, f"alert draft ({f['type']})", task="alert", max_tokens=8000, system=SYSTEM,
                                    tools=[TOOL], tool_choice={"type": "auto"},
                                    messages=[{"role": "user", "content": msg}])
        for b in resp.content:
            if b.type == "tool_use" and b.name == "write_alert":
                return dict(b.input)
        text = "".join(getattr(b, "text", "") for b in resp.content)
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return None


# ---------- safeguard: every number in the draft must come from the facts ----------
def _nums(text):
    text = str(text).translate(NE_DIGITS)
    out = set()
    for t in re.findall(r"\d{1,2}:\d{2}|\d+(?:\.\d+)?", text):
        if ":" in t:
            h, m = t.split(":")
            out.add(f"{int(h)}:{m}")
        else:
            out.add(str(float(t)).rstrip("0").rstrip("."))
    return out


HINDI_HINTS = [("\u095c", "ड़ is Hindi; Nepali uses ड"), ("\u095d", "ढ़ is Hindi; Nepali uses ढ (बाढी)"),
               ("\u093c", "nukta (़) is Hindi spelling"), ("बाढ़", "Nepali: बाढी"), ("कोसी", "Nepali: कोशी"),
               ("नहीं", "Hindi; Nepali: होइन / छैन"), (" और ", "Hindi; Nepali: र"), (" है", "Hindi; Nepali: छ"),
               ("नपार गर्नु", "Nepali: पार नगर्नुहोस्"), ("नपसनु", "Nepali: नपस्नुहोस्")]


def nepali_warnings(text):
    """Cheap check for Hindi-style spellings in the Nepali text. A person still reads every word."""
    text = f" {text or ''} "
    seen, out = set(), []
    for pat, why in HINDI_HINTS:
        if pat in text and why not in seen:
            seen.add(why)
            out.append(why)
    return out


def unverified_numbers(draft, facts):
    known = _nums(json.dumps(facts, ensure_ascii=False))
    found = _nums(draft.get("english", "")) | _nums(draft.get("nepali", ""))
    return sorted(found - known)


# ---------- human review ----------
def review(draft, facts, flags, decision=None, reviewer="unknown", edits=None):
    print(f"\n=== DRAFT ({draft.get('severity')}) for {draft.get('audience')} ===")
    print("EN:", draft.get("english"))
    print("NE:", draft.get("nepali"))
    if os.name == "nt":
        print("    (The Windows console can't draw Nepali letters properly. Read it in the dashboard, Alerts tab.)")
    print("Uncertainty:", draft.get("uncertainty"))
    print("Numbers not found in source data:", flags if flags else "none")
    ne_warn = nepali_warnings(draft.get("nepali"))
    print("Nepali spelling to check:", "; ".join(ne_warn) if ne_warn else "none found (still read it)")
    if decision is None:
        choice = ""
        while choice not in ("a", "e", "r"):   # no silent default: Enter alone asks again
            choice = input("\nType a (approve), e (edit) or r (reject), then Enter: ").strip().lower()[:1]
        decision = {"a": "approve", "e": "edit", "r": "reject"}[choice]
        name = ""
        while not name:
            name = input("Your name: ").strip()
        reviewer = name
    final = dict(draft)
    if decision == "edit":
        edits = edits or {"english": input("New English (blank = keep): ").strip(),
                          "nepali": input("New Nepali (blank = keep): ").strip()}
        final.update({k: v for k, v in edits.items() if v})
        decision = "approve"
    reason = None
    if decision == "reject":
        reason = (edits or {}).get("reason") or (input("Reason for rejecting: ").strip() if sys.stdin.isatty() else "")
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "decision": decision,
             "reviewer": reviewer, "reason": reason, "facts": facts, "ai_draft": draft, "final": final,
             "unverified_numbers": flags, "nepali_warnings": nepali_warnings(final.get("nepali")), "sent": False}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "alert_log.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"\n{decision.upper()} by {reviewer}. Logged to outputs/alert_log.jsonl. "
          f"{'Ready to send (demo: not sent).' if decision == 'approve' else 'Not sent.'}")
    return entry


def main():
    _utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["surge", "forecast", "lake"], required=True)
    ap.add_argument("--station", default=next(iter(STATIONS)))
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--decision", choices=["approve", "reject"], help="skip the prompt (scripts/tests)")
    ap.add_argument("--reviewer", default="unknown")
    a = ap.parse_args()
    facts = {"surge": facts_surge, "lake": facts_lake}.get(a.source, lambda: facts_forecast(a.station))()
    draft = None
    if not a.mock and not claude_client.has_key():
        print("No API key, so using the standard wording. (Add the key to .env to use Claude.)")
    elif not a.mock:
        try:
            draft = claude_draft(facts)
        except Exception as e:  # no key, no network, API error -> template, and say so
            print(f"Claude failed: {claude_client.explain(e)} Using the standard wording.")
    if draft is None:
        draft = template_draft(facts)
        draft["_source"] = "template"
    else:
        draft["_source"] = "claude"
    review(draft, facts, unverified_numbers(draft, facts), a.decision, a.reviewer)


if __name__ == "__main__":
    main()
