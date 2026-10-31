"""Sajag web app. Run:  python server.py   (opens http://localhost:8600)
Standard library only. Two views: residents (no login) and officials (name + passcode).
Officials see the data and make every decision; residents see an alert only after an official approves it."""
import argparse
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading
import traceback
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import pandas as pd

import claude_client
import draft_alert as da
import sim as simulation
import social_parser as sp
import surge_eta as se
from config import (ADMIN_PASSCODE, BUILD, CLAUDE_BUDGET_USD, OUT_DIR, RIVERS, ROOT, STATIONS, write_json)

WEB = os.path.join(ROOT, "web")
DATA_DIR = os.environ.get("SAJAG_DATA") or os.path.join(ROOT, "data")
SAMPLE_POSTS = os.path.join(ROOT, "data", "sample_posts_SYNTHETIC.json")
MOCK_ANSWERS = os.path.join(ROOT, "data", "mock_responses_SYNTHETIC.json")
CACHE = os.path.join(ROOT, "data", "claude_cache.json")
LOCK = threading.Lock()
SESSIONS = {}      # token -> {"name": ...}
PUBLISHED = []     # alerts approved and sent to residents (this server session)
SIM = simulation.Sim()


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def out(name):
    return os.path.join(OUT_DIR, name)


def read_json(path):
    try:
        return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
    except (ValueError, OSError):
        return None


def run_script(args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable] + args, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    return r.returncode, (r.stdout + r.stderr)[-3000:]


# ---------- data for the official view ----------
_CSV = {}   # path -> (mtime, DataFrame): river files are read once, not on every page refresh


def river_csv(k):
    path = os.path.join(DATA_DIR, f"{k}.csv")
    if not os.path.exists(path):
        return None
    mt = os.path.getmtime(path)
    if path not in _CSV or _CSV[path][0] != mt:
        df = pd.read_csv(path, parse_dates=["date"]).dropna(subset=["discharge"])
        _CSV[path] = (mt, df)
    return _CSV[path][1]


def forecast_state(k=None):
    """River forecast for one station (default: the Bhotekoshi-Trishuli station)."""
    k = k or RIVERS[0]["station"]
    if not os.path.exists(out(f"model_{k}.joblib")):
        return None
    pred = read_json(out(f"prediction_{k}.json"))
    m = read_json(out(f"metrics_{k}.json")) or {}
    hist, peaks, span = [], [], None
    df = river_csv(k)
    if df is not None and len(df):
        h = df.tail(120)
        hist = [{"d": d.strftime("%Y-%m-%d"), "q": round(float(q), 1)} for d, q in zip(h["date"], h["discharge"])]
        yearly = df.loc[df.groupby(df["date"].dt.year)["discharge"].idxmax()]          # biggest flow each year
        top = yearly.sort_values("discharge", ascending=False).head(5)
        peaks = [{"date": d.strftime("%Y-%m-%d"), "q": round(float(q))} for d, q in zip(top["date"], top["discharge"])]
        span = [int(df["date"].dt.year.min()), int(df["date"].dt.year.max())]
    ev = m.get("model_events") or {}
    return {"station": k, "name": STATIONS[k]["name"].replace(" @ ", " at "), "prediction": pred, "history": hist,
            "peaks": peaks, "years": span, "caught": ev.get("warned"), "of": ev.get("total")}


STATUS = {"NORMAL": "normal", "WARN": "watch", "ABOVE_DANGER_NOW": "danger"}


def rivers_view():
    """Every river: clickable once its station has a model; status from today's forecast (or the simulation)."""
    view = []
    for i, r in enumerate(RIVERS):
        st = r.get("station")
        has_model = bool(st) and os.path.exists(out(f"model_{st}.joblib"))
        pred = read_json(out(f"prediction_{st}.json")) if has_model else None
        status = STATUS.get((pred or {}).get("status"), "nodata" if not has_model else "normal")
        if i == 0 and SIM.running and SIM.detected:
            status = "danger"
        pt = STATIONS.get(st, {})
        view.append({"id": r["id"], "name": r["name"], "ne": r["ne"], "station": st,
                     "place": pt.get("name", "").split(" @ ")[-1], "lat": pt.get("lat"), "lon": pt.get("lon"),
                     "active": bool(r["active"] or has_model), "status": status})
    return view


def lakes_state():
    s = read_json(out("lakes_summary.json"))
    if not s:
        return None
    lakes = []
    for r in s.get("ranking", []):
        name = r["lake"]
        scenes = [dict(x) for x in s.get("scenes", []) if x["lake"] == name]
        for x in scenes:
            img = x.get("image")
            x["url"] = f"/out/{img}" if img and os.path.exists(out(img)) else None
        accepted = [x for x in scenes if x.get("human") and x["human"]["decision"] == "accept"]
        featured = accepted or [x for x in scenes if x.get("used")]
        fdates = {x["date"] for x in featured}
        lakes.append({"lake": name, "summary": r, "featured": featured,
                      "others": [x for x in scenes if x["date"] not in fdates],
                      "combined": f"/out/lake_{name}.png" if os.path.exists(out(f"lake_{name}.png")) else None})
    return lakes


def triage_view(q, n, source):
    if not q:
        return None

    def card(c):
        return {"urgency": c["urgency"], "need": c["category"], "place": c["location"], "people": c["people_count"],
                "households": c["households"], "vulnerable": c["vulnerable"], "reports": c["n_reports"],
                "posts": c["post_ids"], "summary": c["summary"]}
    return {"n": n, "source": source,
            "action": [card(c) for c in q["action_queue"]],
            "verify": [dict(card(c), reason=c["reports"][0].get("rumor_reason")) for c in q["verify_first"]],
            "missing": [{"post": r["post_id"], "place": r["location_normalized"], "summary": r["summary_en"]}
                        for r in q["missing_persons"]],
            "offers": [{"post": r["post_id"], "summary": r["summary_en"], "matches": r.get("suggested_matches", [])}
                       for r in q["offers_of_help"]],
            "official": [r["summary_en"] for r in q["official_updates"]],
            "ignored": [{"post": r["post_id"], "why": r["urgency_reason"]} for r in q["ignored"]]}


def alert_log():
    p = out("alert_log.jsonl")
    rows = []
    key = dispatch_key() if SIM.running else None
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            run = str(e["facts"].get("_run") or "")
            if (key and run != key) or (not key and run.startswith("sim:")):
                continue   # during a simulation: this run only; otherwise: decisions made outside simulations
            rows.append({"time": e["time"], "decision": e["decision"], "by": e["reviewer"],
                         "about": e["facts"].get("type"),
                         "edited": e["final"].get("english") != e["ai_draft"].get("english")})
    return rows[::-1][:15]


def dispatch_key():
    """Which run a dispatch belongs to: this simulation, or this batch of example posts. Reset = new run."""
    if SIM.running:
        return "sim:" + SIM.run_id
    t = read_json(out("triage.json")) or {}
    return "examples:" + str(t.get("batch", ""))


def dispatched():
    """Teams sent in the current run only (the log file keeps every dispatch as an audit trail)."""
    p = out("dispatch_log.jsonl")
    if not os.path.exists(p):
        return []
    key, rows = dispatch_key(), []
    for line in open(p, encoding="utf-8"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("run") == key:
            rows.append(e["posts"])
    return rows


def current_alert():
    """What residents see: an alert approved during this simulation run (or, with no simulation, this session)."""
    run = SIM.run_id if SIM.running else None
    for a in reversed(PUBLISHED):
        if a["run_id"] == run:
            return a
    return None


def default_replay():
    return {"detected_at": "Rasuwagadhi (border)", "time": "08:40", "satellite_hours": 0,
            "rows": se.eta_table("Rasuwagadhi (border)", "08:40", 0)}


def admin_state(session):
    sv = SIM.view()
    if sv.get("running"):
        tri = triage_view(sv.pop("queues", None), len(sv.get("feed", [])),
                          "Claude" if sv.get("use_claude") else "saved answers")
    else:
        last = read_json(out("triage.json"))
        tri = triage_view(last["queues"], len(last["reports"]), "example posts") if last else None
    return {"name": session["name"], "build": BUILD, "spend": round(claude_client.spent(), 4), "cap": CLAUDE_BUDGET_USD,
            "has_key": claude_client.has_key(), "rivers": rivers_view(), "forecast": forecast_state(),
            "forecasts": {r["id"]: forecast_state(r["station"]) for r in rivers_view() if r["active"] and r["station"]},
            "lakes": lakes_state(),
            "sim": sv, "replay": None if sv.get("running") else (read_json(out("surge_eta.json")) or default_replay()),
            "places": [p for p, _, _ in se.CHECKPOINTS], "triage": tri, "alerts": alert_log(),
            "dispatched": dispatched(), "published": current_alert(), "map": simulation.map_points(),
            "stations": {k: v["name"].replace(" @ ", " at ") for k, v in STATIONS.items()}}


def public_state():
    sv = SIM.view()
    alert = current_alert()
    towns, front = [], None
    if alert and sv.get("running"):
        towns, front = sv["towns"], sv["front_km"]
    return {"rivers": [{k: r[k] for k in ("id", "name", "ne", "active", "status", "place", "lat", "lon")} for r in rivers_view()],
            "simulation": bool(sv.get("running")), "clock": sv.get("clock"),
            "alert": {k: alert[k] for k in ("nepali", "english", "severity", "sent_at", "sim_clock")} if alert else None,
            "towns": towns, "front_km": front, "map": simulation.map_points()}


# ---------- actions ----------
def do_login(body):
    name, code = (body.get("name") or "").strip(), body.get("passcode") or ""
    if not name:
        raise ApiError("Add your name.")
    if not secrets.compare_digest(str(code), str(ADMIN_PASSCODE)):
        raise ApiError("Wrong passcode.", 401)
    token = secrets.token_urlsafe(24)
    SESSIONS[token] = {"name": name}
    return {"token": token, "name": name}


def do_logout(body, session):
    for t, s in list(SESSIONS.items()):
        if s is session:
            SESSIONS.pop(t, None)
    return {"ok": True}


def do_sim_start(body, session):
    spm = body.get("seconds_per_minute")
    if spm is not None and not (0.01 <= float(spm) <= 30):
        raise ApiError("Speed must be between 0.01 and 30 seconds per simulated minute.")
    with LOCK:
        PUBLISHED[:] = [a for a in PUBLISHED if a["run_id"] is None]
    run = SIM.start(use_claude=bool(body.get("use_claude")) and claude_client.has_key(), seconds_per_minute=spm)
    print(f"[sim] started run {run} by {session['name']}")
    return {"run_id": run}


def do_sim_reset(body, session):
    SIM.reset()
    with LOCK:
        PUBLISHED[:] = [a for a in PUBLISHED if a["run_id"] is None]
    print(f"[sim] reset by {session['name']}")
    return {"ok": True}


def do_sim_claude(body, session):
    with SIM.lock:
        SIM.use_claude = bool(body.get("use_claude")) and claude_client.has_key()
    return {"use_claude": SIM.use_claude}


def do_replay(body, session):
    if SIM.running:
        raise ApiError("Reset the simulation first.")
    at, t = body.get("at") or "Rasuwagadhi (border)", body.get("time") or "08:40"
    try:
        rows = se.eta_table(at, t, 0)
    except (ValueError, SystemExit):
        raise ApiError("Write the time like 08:40.")
    data = {"detected_at": at, "time": t, "satellite_hours": 0, "rows": rows}
    write_json(out("surge_eta.json"), data, indent=2)
    return data


def do_triage(body, session):
    use_claude = bool(body.get("use_claude"))
    if use_claude and not claude_client.has_key():
        raise ApiError("No API key. Add it to .env, or turn Claude off.")
    posts = sp.load_posts(SAMPLE_POSTS)
    mock = None if use_claude else MOCK_ANSWERS
    try:
        raw = sp.extract(posts, mock_path=mock, cache_path=CACHE if not mock else None)
    except SystemExit as e:
        raise ApiError(str(e))
    except Exception as e:
        raise ApiError(claude_client.explain(e))
    reports = sp.attach(posts, raw)
    q = sp.build_queues(reports)
    with LOCK:
        write_json(out("triage.json"), {"reports": reports, "queues": q, "batch": secrets.token_hex(4)}, indent=1)
    return {"triage": triage_view(q, len(posts), "Claude" if not mock else "saved answers")}


def do_dispatch(body, session):
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "by": session["name"], "place": body.get("place"),
             "need": body.get("need"), "posts": body.get("posts") or [], "run": dispatch_key()}
    with LOCK, open(out("dispatch_log.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return {"dispatched": dispatched()}


def checks(english, nepali, facts):
    return {"flags": da.unverified_numbers({"english": english, "nepali": nepali}, facts),
            "nepali_warnings": da.nepali_warnings(nepali)}


BASIS = {"surge": "Based on the Rasuwagadhi river gauge and arrival times. Social media posts are not used.",
         "forecast": "Based on the river forecast model. Social media posts are not used.",
         "lake": "Based on satellite lake measurements. Social media posts are not used."}


def do_draft(body, session):
    src = body.get("source", "surge")
    if src not in BASIS:
        raise ApiError("Unknown alert type.")
    if src == "surge" and SIM.running and not SIM.detected:
        raise ApiError("No surge detected yet.")
    try:
        facts = {"surge": da.facts_surge, "lake": da.facts_lake}.get(
            src, lambda: da.facts_forecast(body.get("station") or next(iter(STATIONS))))()
    except SystemExit:
        raise ApiError("Nothing to write about yet.")
    draft, note = None, None
    if body.get("use_claude"):
        if not claude_client.has_key():
            note = "No API key, so this is the standard wording."
        else:
            try:
                draft = da.claude_draft(facts)
            except Exception as e:
                note = f"Claude didn't answer ({claude_client.explain(e)}). Standard wording instead."
    draft = dict(draft or da.template_draft(facts), _source="claude" if draft else "template")
    return {"draft": draft, "facts": facts, "note": note, "basis": BASIS[src],
            **checks(draft.get("english"), draft.get("nepali"), facts)}


def do_decide(body, session):
    decision = body.get("decision")
    if decision not in ("approve", "reject"):
        raise ApiError("Unknown decision.")
    draft, facts = body.get("draft") or {}, body.get("facts") or {}
    en, ne = body.get("english", draft.get("english")), body.get("nepali", draft.get("nepali"))
    c = checks(en, ne, facts)
    by = session["name"]
    facts = dict(facts, _run=dispatch_key())   # logged with the decision, so each run's table starts clean
    if decision == "reject":
        reason = (body.get("reason") or "").strip()
        if not reason:
            raise ApiError("Add a reason for rejecting.")
        with LOCK:
            da.review(draft, facts, c["flags"], decision="reject", reviewer=by, edits={"reason": reason})
    else:
        edited = en != draft.get("english") or ne != draft.get("nepali")
        sv = SIM.view()
        with LOCK:
            da.review(draft, facts, c["flags"], decision="edit" if edited else "approve", reviewer=by,
                      edits={"english": en, "nepali": ne} if edited else None)
            PUBLISHED.append({"run_id": SIM.run_id if SIM.running else None, "by": by, "about": facts.get("type"),
                              "severity": draft.get("severity"), "nepali": ne, "english": en,
                              "sent_at": datetime.now().strftime("%H:%M"), "sim_clock": sv.get("clock")})
    return {"alerts": alert_log(), "published": current_alert()}


def do_refresh(body, session):
    k = body.get("station") or RIVERS[0]["station"]
    if k not in STATIONS:
        raise ApiError("Unknown station.")
    code, log = run_script(["predict_now.py", "--station", k])
    if code != 0:
        last = log.strip().splitlines()[-1] if log.strip() else ""
        raise ApiError(f"Couldn't refresh: {last}", 502)
    return {"forecast": forecast_state(k)}


OPEN_POST = {"/api/login": do_login}
AUTH_POST = {"/api/logout": do_logout, "/api/sim/start": do_sim_start, "/api/sim/reset": do_sim_reset,
             "/api/sim/claude": do_sim_claude, "/api/replay": do_replay, "/api/triage": do_triage,
             "/api/dispatch": do_dispatch, "/api/alert/draft": do_draft,
             "/api/alert/check": lambda b, s: checks(b.get("english"), b.get("nepali"), b.get("facts") or {}),
             "/api/alert/decide": do_decide, "/api/forecast/refresh": do_refresh}


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    server_version = "Sajag"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _session(self):
        s = SESSIONS.get(self.headers.get("X-Sajag-Token") or "")
        if not s:
            raise ApiError("Please log in again.", 401)
        return s

    def _fail(self, e):
        code = getattr(e, "code", 500)
        if not isinstance(e, ApiError):
            tb = traceback.format_exc()
            try:
                with open(out("server_errors.log"), "a", encoding="utf-8") as f:
                    f.write(f"--- {datetime.now().isoformat(timespec='seconds')} {self.path} (build {BUILD})\n{tb}\n")
            except OSError:
                pass
            print(tb, file=sys.stderr)
            msg = f"{type(e).__name__}: {e}"
        else:
            msg = str(e)
        self._send(code, {"error": msg})

    def do_GET(self):
        try:
            u = urlparse(self.path)
            if u.path == "/api/public/state":
                return self._send(200, public_state())
            if u.path == "/api/admin/state":
                return self._send(200, admin_state(self._session()))
            if u.path.startswith("/out/"):
                name = u.path[5:]
                if ".." in name or not re.fullmatch(r"(lakes/)?[\w.-]+\.png", name) or not os.path.exists(out(name)):
                    return self._send(404, {"error": "not found"})
                return self._send(200, open(out(name), "rb").read(), "image/png")
            if u.path == "/map_data.json" and not os.path.exists(os.path.join(WEB, "map_data.json")):
                return self._send(200, {"border": [], "rivers": []})   # no downloaded map yet: app uses its fallback
            rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            path = os.path.abspath(os.path.join(WEB, rel))
            if not path.startswith(os.path.abspath(WEB) + os.sep) or not os.path.isfile(path):
                return self._send(404, {"error": "not found"})
            ctype = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                     ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml"}.get(
                os.path.splitext(path)[1], mimetypes.guess_type(path)[0] or "application/octet-stream")
            return self._send(200, open(path, "rb").read(), ctype)
        except Exception as e:
            self._fail(e)

    def do_POST(self):
        try:
            p = urlparse(self.path).path
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
            if p in OPEN_POST:
                return self._send(200, OPEN_POST[p](body))
            if p in AUTH_POST:
                return self._send(200, AUTH_POST[p](body, self._session()))
            return self._send(404, {"error": "not found"})
        except Exception as e:
            self._fail(e)


def make_server(port=8600, tries=20):
    for p in range(port, port + tries):
        try:
            return ThreadingHTTPServer(("127.0.0.1", p), Handler)
        except OSError:
            continue
    raise SystemExit(f"No free port between {port} and {port + tries - 1}.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8600)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    srv = make_server(a.port)
    url = f"http://localhost:{srv.server_address[1]}"
    print(f"Sajag {BUILD} running at {url}  (Ctrl+C to stop)")
    print("Official passcode: " + ("(set in .env)" if os.environ.get("SAJAG_ADMIN_PASSCODE") else ADMIN_PASSCODE))
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()