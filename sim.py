"""Flood simulation for the demo. A surge comes down the Bhotekoshi-Trishuli on a fast clock.

Timeline (simulated clock, starts 08:30; config.SIM_SECONDS_PER_MINUTE real seconds per simulated minute):
  08:40  Rasuwagadhi gauge jumps (surge detected), arrival times computed for every town
  08:41  last gauge reading, then it goes silent (destroyed, as on 26 Aug 2026)
  08:46+ social media posts arrive in waves (data/sim_posts_SYNTHETIC.json); each wave is read by
         Claude (or the saved answers in data/sim_mock_SYNTHETIC.json if Claude is off or fails)
  towns are hit at the times in surge_eta.py (replayed speeds of the 26 Aug 2026 flood)
Residents see nothing until an official approves an alert (server.py)."""
import json
import math
import os
import threading
import time
import uuid

import claude_client
import social_parser as sp
import surge_eta as se
from config import OUT_DIR, ROOT, SIM_SECONDS_PER_MINUTE, write_json

START, DETECT, GAUGE_LAST = "08:30", "08:40", "08:41"
POSTS_FILE = os.path.join(ROOT, "data", "sim_posts_SYNTHETIC.json")
MOCK_FILE = os.path.join(ROOT, "data", "sim_mock_SYNTHETIC.json")
DETECTED_AT = "Rasuwagadhi (border)"

# Approximate positions (lat, lon) for the map. Not survey-grade.
MAP_POINTS = {"Rasuwagadhi (border)": (28.276, 85.379), "Timure": (28.255, 85.372), "Syaphrubesi": (28.160, 85.338),
              "Betrawati": (27.970, 85.185), "Trishuli Bazar": (27.900, 85.150), "Galchhi": (27.790, 84.960),
              "Malekhu": (27.818, 84.840), "Muglin": (27.857, 84.558), "Devghat": (27.742, 84.428)}
KATHMANDU = (27.717, 85.324)


def to_min(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def to_hhmm(minutes):
    minutes = int(math.floor(minutes))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def load_posts():
    posts = json.load(open(POSTS_FILE, encoding="utf-8"))
    for p in posts:
        p["min"] = to_min(p["at"])
        p["timestamp"] = f"2026-10-31T{p['at']}:00+05:45"
    return sorted(posts, key=lambda p: p["min"])


def arrival_rows():
    """Arrival time per town for a surge detected at the border at 08:40."""
    return se.eta_table(DETECTED_AT, DETECT, 0)


def front_km(clock_min):
    """How far down the river (km below the border) the flood front is at this simulated time."""
    t = clock_min - to_min(DETECT)
    if t <= 0:
        return 0.0
    offs = se.minutes_after_border()
    pts = sorted((km, offs[name][0]) for name, km, _ in se.CHECKPOINTS)
    for (k1, m1), (k2, m2) in zip(pts, pts[1:]):
        if m1 <= t <= m2:
            return k1 + (k2 - k1) * (t - m1) / max(m2 - m1, 1e-9)
    return float(pts[-1][0])


def town_status(clock_min):
    """Per town: hit / soon (<= 60 min) / later, with minutes left. Empty before detection."""
    if clock_min < to_min(DETECT):
        return []
    out = []
    for r in arrival_rows():
        left = to_min(r["eta"]) - clock_min
        out.append({"place": r["place"], "eta": r["eta"], "km": r["river_km"], "estimated": r["basis"] == "estimated",
                    "minutes_left": round(left), "status": "hit" if left <= 0 else ("soon" if left <= 60 else "later")})
    return out


def gauge_series(clock_min):
    """Simulated Rasuwagadhi water level (m), one reading per simulated minute until the gauge dies."""
    pts = []
    m = to_min(START)
    end = min(clock_min, to_min(GAUGE_LAST))
    while m <= end:
        if m < to_min(DETECT):
            level = 1.55 + 0.04 * math.sin(m / 2.0)
        else:
            level = {to_min(DETECT): 3.9, to_min(GAUGE_LAST): 5.2}.get(m, 5.2)
        pts.append({"t": to_hhmm(m), "level": round(level, 2)})
        m += 1
    return pts


class Sim:
    def __init__(self):
        self.lock = threading.RLock()
        self.posts = load_posts()
        self.mock = {r["post_id"]: r for r in json.load(open(MOCK_FILE, encoding="utf-8"))}
        self._clear()

    def _clear(self):
        self.run_id, self.t0, self.spm, self.use_claude = None, None, SIM_SECONDS_PER_MINUTE, False
        self.detected, self.feed, self.reports, self.queues = False, [], {}, None
        self.pending, self.parsing, self.notes, self.events = [], False, [], []
        self._stop = threading.Event()

    # ---------- control ----------
    def start(self, use_claude=False, seconds_per_minute=None):
        self.reset()
        with self.lock:
            self.run_id = uuid.uuid4().hex[:8]
            self.spm = float(seconds_per_minute or SIM_SECONDS_PER_MINUTE)
            self.use_claude = bool(use_claude)
            self.t0 = time.time()
            run = self.run_id
        threading.Thread(target=self._loop, args=(run,), daemon=True).start()
        return self.run_id

    def reset(self):
        with self.lock:
            self._stop.set()
            self._clear()

    @property
    def running(self):
        return self.t0 is not None

    def clock(self):
        if self.t0 is None:
            return None
        return to_min(START) + (time.time() - self.t0) / self.spm

    # ---------- engine ----------
    def _loop(self, run):
        stop = self._stop
        while not stop.is_set():
            self.tick(run)
            stop.wait(0.2)

    def tick(self, run=None):
        with self.lock:
            if self.t0 is None or (run and run != self.run_id):
                return
            now = self.clock()
            if not self.detected and now >= to_min(DETECT):
                self.detected = True
                rows = arrival_rows()
                write_json(os.path.join(OUT_DIR, "surge_eta.json"),
                           {"detected_at": DETECTED_AT, "time": DETECT, "satellite_hours": 0, "rows": rows,
                            "simulated": True}, indent=2)
                self.events.append({"t": DETECT, "what": "Surge detected: Rasuwagadhi gauge jumped from 1.6 m to 3.9 m"})
            if self.detected and now >= to_min(GAUGE_LAST) + 2 and not any(e.get("kind") == "silent" for e in self.events):
                self.events.append({"t": to_hhmm(to_min(GAUGE_LAST) + 2), "kind": "silent",
                                    "what": "Rasuwagadhi gauge stopped reporting (last reading 08:41)"})
            seen = {p["id"] for p in self.feed}
            due = [p for p in self.posts if p["min"] <= now and p["id"] not in seen]
            if due:
                if not self.feed:
                    self.events.append({"t": due[0]["at"], "what": "First social media posts"})
                self.feed.extend(due)
                self.pending.extend(due)
            if self.pending and not self.parsing:
                batch, self.pending, self.parsing = self.pending, [], True
                use_claude, run_id = self.use_claude, self.run_id
            else:
                return
        self._parse(batch, use_claude, run_id)

    def _parse(self, batch, use_claude, run_id):
        try:
            posts = [{"id": p["id"], "text": p["text"], "source": p["source"], "timestamp": p["timestamp"]} for p in batch]
            note, raw = None, None
            if use_claude and claude_client.has_key():
                try:
                    raw = sp.extract(posts)
                except BaseException as e:  # includes SystemExit from the parser
                    note = f"Claude failed ({claude_client.explain(e) if isinstance(e, Exception) else e}); used saved answers"
            if raw is None:
                raw = [self.mock[p["id"]] for p in posts if p["id"] in self.mock]
            reports = sp.attach(posts, raw)
            with self.lock:
                if run_id != self.run_id:   # reset while parsing: drop stale results
                    return
                for r in reports:
                    self.reports[r["post_id"]] = r
                ordered = [self.reports[p["id"]] for p in self.feed if p["id"] in self.reports]
                self.queues = sp.build_queues(ordered)
                if note:
                    self.notes.append(note)
        finally:
            with self.lock:
                if run_id == self.run_id:
                    self.parsing = False   # never leave the engine stuck, even after an error

    # ---------- views ----------
    def view(self):
        with self.lock:
            now = self.clock()
            if now is None:
                return {"running": False}
            parsed = set(self.reports)
            return {"running": True, "run_id": self.run_id, "clock": to_hhmm(now), "clock_min": now,
                    "seconds_per_minute": self.spm, "use_claude": self.use_claude, "detected": self.detected,
                    "events": list(self.events), "gauge": gauge_series(now),
                    "gauge_silent": self.detected and now >= to_min(GAUGE_LAST) + 2,
                    "towns": town_status(now), "front_km": round(front_km(now), 1),
                    "feed": [{"id": p["id"], "at": p["at"], "source": p["source"], "text": p["text"],
                              "read": p["id"] in parsed} for p in self.feed][::-1],
                    "parsing": self.parsing or bool(self.pending), "queues": self.queues, "notes": list(self.notes),
                    "total_posts": len(self.posts)}


def map_points():
    return {"towns": [{"place": p, "lat": la, "lon": lo, "km": km} for (p, km, _) in se.CHECKPOINTS
                      for (la, lo) in [MAP_POINTS[p]]],
            "kathmandu": {"lat": KATHMANDU[0], "lon": KATHMANDU[1]}}
