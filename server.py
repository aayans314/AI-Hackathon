"""Sajag web app. Run:  python server.py   (opens http://localhost:8600)
Standard library only. Serves web/ and a small JSON API over the existing scripts.
Every decision (lake outlines, alerts, team sent) needs a name and is logged."""
import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import threading
import traceback
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pandas as pd

import claude_client
import draft_alert as da
import ndwi_lakes as nl
import social_parser as sp
import surge_eta as se
from config import BUILD, CLAUDE_BUDGET_USD, OUT_DIR, ROOT, STATIONS, write_json

WEB = os.path.join(ROOT, "web")
DATA_DIR = os.environ.get("SAJAG_DATA") or os.path.join(ROOT, "data")
LAKES_ROOT = os.environ.get("SAJAG_LAKES") or os.path.join(DATA_DIR, "lakes")
SAMPLE_POSTS = os.path.join(ROOT, "data", "sample_posts_SYNTHETIC.json")
MOCK_ANSWERS = os.path.join(ROOT, "data", "mock_responses_SYNTHETIC.json")
CACHE = os.path.join(ROOT, "data", "claude_cache.json")
LOCK = threading.Lock()   # one writer at a time for logs and reruns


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


def need_name(body):
    name = (body.get("by") or "").strip()
    if not name:
        raise ApiError("Add your name first.")
    return name


# ---------- state builders ----------
def forecast_state():
    stations = [k for k in STATIONS if os.path.exists(out(f"model_{k}.joblib"))]
    if not stations:
        return None
    k = stations[0]
    pred = read_json(out(f"prediction_{k}.json"))
    m = read_json(out(f"metrics_{k}.json")) or {}
    hist = []
    csv = os.path.join(DATA_DIR, f"{k}.csv")
    if os.path.exists(csv):
        h = pd.read_csv(csv, parse_dates=["date"]).dropna(subset=["discharge"]).tail(120)
        hist = [{"d": d.strftime("%Y-%m-%d"), "q": round(float(q), 1)} for d, q in zip(h["date"], h["discharge"])]
    ev = lambda key: m.get(f"{key}_events") or {}
    return {"station": k, "name": STATIONS[k]["name"], "prediction": pred, "history": hist,
            "test_period": m.get("test_period"),
            "skill": {"model": ev("model"), "persistence": ev("persistence"), "rain": ev("baseline"),
                      "model_false_alarms": m.get("model_false_alarm_days_per_year"),
                      "persistence_false_alarms": m.get("persistence_false_alarm_days_per_year")},
            "has_plot": os.path.exists(out(f"plot_{k}.png"))}


def lakes_state():
    s = read_json(out("lakes_summary.json"))
    if not s:
        return None
    lakes = []
    for r in s.get("ranking", []):
        name = r["lake"]
        lakes.append({"lake": name, "summary": r,
                      "scenes": [x for x in s.get("scenes", []) if x["lake"] == name],
                      "image": f"/out/lake_{name}.png" if os.path.exists(out(f"lake_{name}.png")) else None,
                      "reviewable": os.path.isdir(os.path.join(LAKES_ROOT, name))})
    return lakes


def surge_state(at="Rasuwagadhi (border)", time="08:40", sat=0.0):
    try:
        rows = se.eta_table(at, time, float(sat))
    except (ValueError, SystemExit):
        raise ApiError("Write the time like 08:40.")
    write_json(out("surge_eta.json"), {"detected_at": at, "time": time, "satellite_hours": float(sat), "rows": rows},
               indent=2)
    chk = se.silent_station_check(["08:40"], now="09:15")
    return {"places": [p for p, _, _ in se.CHECKPOINTS], "at": at, "time": time, "sat": float(sat),
            "rows": rows, "silent": chk}


def triage_view(q, n, source):
    def card(c):
        return {"urgency": c["urgency"], "need": c["category"], "place": c["location"],
                "people": c["people_count"], "households": c["households"], "vulnerable": c["vulnerable"],
                "reports": c["n_reports"], "posts": c["post_ids"], "summary": c["summary"], "why": c["why"]}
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
    if not os.path.exists(p):
        return []
    rows = []
    for line in open(p, encoding="utf-8"):
        if line.strip():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            rows.append({"time": e["time"], "decision": e["decision"], "by": e["reviewer"],
                         "about": e["facts"].get("type"), "edited": e["final"].get("english") != e["ai_draft"].get("english"),
                         "flags": e.get("unverified_numbers", []), "nepali": e.get("nepali_warnings", [])})
    return rows[::-1][:20]


def dispatched():
    p = out("dispatch_log.jsonl")
    if not os.path.exists(p):
        return []
    return [json.loads(l)["posts"] for l in open(p, encoding="utf-8") if l.strip()]


def state():
    tri = read_json(out("triage.json"))
    return {"build": BUILD, "spend": round(claude_client.spent(), 4), "cap": CLAUDE_BUDGET_USD,
            "has_key": claude_client.has_key(), "forecast": forecast_state(), "lakes": lakes_state(),
            "surge": surge_state(), "alerts": alert_log(), "dispatched": dispatched(),
            "triage": triage_view(tri["queues"], len(tri["reports"]), "last run") if tri else None,
            "stations": {k: v["name"] for k, v in STATIONS.items()}}


# ---------- actions ----------
def do_triage(body):
    use_claude = bool(body.get("use_claude"))
    text = (body.get("text") or "").strip()
    if text:
        path = os.path.join(tempfile.mkdtemp(), "posts.txt")
        open(path, "w", encoding="utf-8").write(text)
    else:
        path = SAMPLE_POSTS
    posts = sp.load_posts(path)
    mock = None
    if not use_claude:
        ids = {p["id"] for p in posts}
        for cand in (CACHE, MOCK_ANSWERS):
            known = read_json(cand) or []
            if ids <= {r["post_id"] for r in known}:
                mock = cand
                break
        if mock is None:
            raise ApiError("Turn on Claude to read new posts.")
    try:
        raw = sp.extract(posts, mock_path=mock, cache_path=CACHE if (mock is None and path == SAMPLE_POSTS) else None)
    except SystemExit as e:
        raise ApiError(str(e))
    except Exception as e:
        raise ApiError(claude_client.explain(e))
    reports = sp.attach(posts, raw)
    q = sp.build_queues(reports)
    with LOCK:
        write_json(out("triage.json"), {"reports": reports, "queues": q}, indent=1)
    return triage_view(q, len(posts), "Claude" if mock is None else "saved answers")


def do_dispatch(body):
    by = need_name(body)
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "by": by, "place": body.get("place"),
             "need": body.get("need"), "posts": body.get("posts") or []}
    with LOCK, open(out("dispatch_log.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return {"ok": True, "dispatched": dispatched()}


def checks(english, nepali, facts):
    return {"flags": da.unverified_numbers({"english": english, "nepali": nepali}, facts),
            "nepali_warnings": da.nepali_warnings(nepali)}


def do_draft(body):
    src = body.get("source", "surge")
    try:
        facts = {"surge": da.facts_surge, "lake": da.facts_lake}.get(
            src, lambda: da.facts_forecast(body.get("station") or next(iter(STATIONS))))()
    except SystemExit:
        raise ApiError("Nothing to write about yet. Run that part of Predict first.")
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
    return {"draft": draft, "facts": facts, "note": note, **checks(draft.get("english"), draft.get("nepali"), facts)}


def do_decide(body):
    by = need_name(body)
    decision = body.get("decision")
    if decision not in ("approve", "reject"):
        raise ApiError("Unknown decision.")
    draft, facts = body.get("draft") or {}, body.get("facts") or {}
    en, ne = body.get("english", draft.get("english")), body.get("nepali", draft.get("nepali"))
    c = checks(en, ne, facts)
    if decision == "reject":
        reason = (body.get("reason") or "").strip()
        if not reason:
            raise ApiError("Add a reason for rejecting.")
        with LOCK:
            da.review(draft, facts, c["flags"], decision="reject", reviewer=by, edits={"reason": reason})
    else:
        edited = en != draft.get("english") or ne != draft.get("nepali")
        with LOCK:
            da.review(draft, facts, c["flags"], decision="edit" if edited else "approve", reviewer=by,
                      edits={"english": en, "nepali": ne} if edited else None)
    return {"ok": True, "alerts": alert_log()}


def do_lake_review(body):
    by = need_name(body)
    lake, dates, decision = body.get("lake"), body.get("dates") or [], body.get("decision")
    folder = os.path.join(LAKES_ROOT, str(lake))
    if not lake or not os.path.isdir(folder) or os.path.dirname(os.path.abspath(folder)) != os.path.abspath(LAKES_ROOT):
        raise ApiError("Unknown lake.")
    if decision not in ("accept", "reject") or not dates:
        raise ApiError("Pick a year first.")
    reason = (body.get("reason") or "").strip() or (
        "outline follows the whole shoreline" if decision == "accept" else "outline misses part of the lake")
    with LOCK:
        nl.save_review(folder, dates, decision, by, reason)
        code, log = run_script(["ndwi_lakes.py", "--root", LAKES_ROOT])
    if code != 0:
        raise ApiError("Lake update failed: " + log[-300:], 500)
    return {"lakes": lakes_state()}


def do_refresh(body):
    k = body.get("station") or next(iter(STATIONS))
    if k not in STATIONS:
        raise ApiError("Unknown station.")
    code, log = run_script(["predict_now.py", "--station", k])
    if code != 0:
        raise ApiError("Couldn't refresh: " + log.strip().splitlines()[-1] if log.strip() else "Couldn't refresh.", 502)
    return {"forecast": forecast_state()}


POST = {"/api/triage": do_triage, "/api/dispatch": do_dispatch, "/api/alert/draft": do_draft,
        "/api/alert/check": lambda b: checks(b.get("english"), b.get("nepali"), b.get("facts") or {}),
        "/api/alert/decide": do_decide, "/api/lakes/review": do_lake_review, "/api/forecast/refresh": do_refresh}


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    server_version = "Sajag"

    def log_message(self, fmt, *args):  # quiet: only errors are printed
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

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
            if u.path == "/api/state":
                return self._send(200, state())
            if u.path == "/api/surge":
                q = parse_qs(u.query)
                return self._send(200, surge_state(q.get("at", ["Rasuwagadhi (border)"])[0],
                                                   q.get("time", ["08:40"])[0], q.get("sat", ["0"])[0] or 0))
            if u.path.startswith("/out/"):
                name = u.path[5:]
                if not re.fullmatch(r"[\w.-]+\.png", name) or not os.path.exists(out(name)):
                    return self._send(404, {"error": "not found"})
                return self._send(200, open(out(name), "rb").read(), "image/png")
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
            fn = POST.get(urlparse(self.path).path)
            if not fn:
                return self._send(404, {"error": "not found"})
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
            return self._send(200, fn(body))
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
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
