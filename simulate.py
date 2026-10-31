"""Control the flood simulation from the terminal. The web app (python server.py) must be running.

  python simulate.py start             # surge at 08:40 on the simulated clock (1 sim minute = 2 s by default)
  python simulate.py start --speed 4   # slower: 4 real seconds per simulated minute
  python simulate.py start --claude    # Claude reads the posts live (otherwise saved answers)
  python simulate.py watch             # print events, posts and alerts as they happen
  python simulate.py status
  python simulate.py reset
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

from config import ADMIN_PASSCODE


def _req(url, body=None, token=None, timeout=5):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                           **({"X-Sajag-Token": token} if token else {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def find_server(port):
    for p in range(port, port + 20):
        try:
            _req(f"http://127.0.0.1:{p}/api/public/state", timeout=1)
            return f"http://127.0.0.1:{p}"
        except (urllib.error.URLError, OSError, ValueError):
            continue
    raise SystemExit("Sajag isn't running. Start it first: python server.py")


def login(base):
    try:
        return _req(base + "/api/login", {"name": "terminal", "passcode": ADMIN_PASSCODE})["token"]
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Login failed: {json.loads(e.read()).get('error')}")


def status_line(st):
    s = st["sim"]
    if not s.get("running"):
        return "Simulation: off"
    nxt = next((t for t in s["towns"] if t["status"] != "hit"), None)
    parts = [f"clock {s['clock']}", "surge detected" if s["detected"] else "no surge yet",
             f"posts {len(s['feed'])}/{s['total_posts']}" + (" (reading...)" if s["parsing"] else "")]
    if nxt:
        parts.append(f"next: {nxt['place']} at {nxt['eta']} ({nxt['minutes_left']} min)")
    parts.append("alert SENT" if st.get("published") else "no alert sent")
    return "Simulation: " + ", ".join(parts)


def watch(base, token):
    seen_events, seen_posts, sent = set(), set(), False
    print("Watching. Ctrl+C to stop.\n")
    try:
        while True:
            st = _req(base + "/api/admin/state", token=token)
            s = st["sim"]
            if not s.get("running"):
                print("Simulation is off.")
                return
            for e in s["events"]:
                if e["t"] + e["what"] not in seen_events:
                    seen_events.add(e["t"] + e["what"])
                    print(f"[{e['t']}] {e['what']}")
            for p in reversed(s["feed"]):
                if p["id"] not in seen_posts:
                    seen_posts.add(p["id"])
                    print(f"[{p['at']}] {p['source']:<9} {p['text']}")
            if st.get("published") and not sent:
                sent = True
                print(f"[{st['published']['sim_clock']}] ALERT SENT to residents: {st['published']['english']}")
            time.sleep(1)
    except KeyboardInterrupt:
        print()


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["start", "reset", "status", "watch"])
    ap.add_argument("--speed", type=float, help="real seconds per simulated minute (default 2)")
    ap.add_argument("--claude", action="store_true", help="Claude reads the posts live")
    ap.add_argument("--port", type=int, default=8600)
    a = ap.parse_args()
    base = find_server(a.port)
    token = login(base)
    if a.action == "start":
        body = {"use_claude": a.claude}
        if a.speed:
            body["seconds_per_minute"] = a.speed
        r = _req(base + "/api/sim/start", body, token)
        print(f"Simulation started (run {r['run_id']}). Surge at 08:40 on the simulated clock.")
        watch(base, token)
    elif a.action == "reset":
        _req(base + "/api/sim/reset", {}, token)
        print("Simulation reset.")
    elif a.action == "status":
        print(status_line(_req(base + "/api/admin/state", token=token)))
    else:
        watch(base, token)


if __name__ == "__main__":
    main()
