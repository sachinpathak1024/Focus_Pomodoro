"""Focus Pomodoro API — owns the timer and all data so every client (web, desktop widget) stays in sync.

Pure standard library. Endpoints (all JSON):
  GET  /api/state                 full state + serverNow (ms)
  GET  /api/events?client=web     Server-Sent Events stream of state on every change
  POST /api/timer                 {action: start|pause|toggle|reset|skip|mode, mode?}
  POST /api/settings              partial settings patch
  POST /api/settings/reset
  POST /api/tasks                 {tasks, activeTaskId?}
  POST /api/history/clear
  POST /api/import                full backup object
"""
import json
import os
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

DATA_FILE = os.environ.get("DATA_FILE", "/data/state.json")
PORT = int(os.environ.get("PORT", "8000"))

DEFAULT_SETTINGS = {
    "focusMin": 25, "shortMin": 5, "longMin": 15, "longEvery": 4,
    "autoStartBreaks": False, "autoStartFocus": False, "dailyGoal": 8,
    "sound": "bell", "volume": 70, "tickDuringFocus": False, "notifications": True,
    "opacity": 85, "hideControlsUntilHover": True,
    "showTask": True, "showDots": True, "showRing": True, "showLabel": True,
    "theme": "tomato",
    "bg": "#1e1e24", "text": "#ffffff", "focusColor": "#ff6347", "shortColor": "#3cc48c", "longColor": "#4c9dff",
    "radius": 18, "font": "system", "glass": True,
}
LIMITS = {"focusMin": (1, 180), "shortMin": (1, 60), "longMin": (1, 90), "longEvery": (1, 12),
          "dailyGoal": (1, 40), "volume": (0, 100), "opacity": (0, 100), "radius": (0, 40)}

lock = threading.Condition()
clients = {}  # client kind -> count of open event streams


def now_ms():
    return int(time.time() * 1000)


def day_key(ms=None):
    return datetime.fromtimestamp((ms or now_ms()) / 1000).strftime("%Y-%m-%d")


def fresh_timer(settings, mode="focus", cycle=0):
    total = duration(settings, mode)
    return {"mode": mode, "running": False, "endAt": 0, "remaining": total, "total": total,
            "cycle": cycle, "startedAt": 0}


def duration(s, mode):
    return int(round({"short": s["shortMin"], "long": s["longMin"]}.get(mode, s["focusMin"]) * 60))


def load():
    st = {"settings": dict(DEFAULT_SETTINGS), "tasks": [], "activeTaskId": None, "history": []}
    try:
        with open(DATA_FILE) as f:
            raw = json.load(f)
        st.update({k: raw[k] for k in ("tasks", "activeTaskId", "history", "timer") if k in raw})
        st["settings"].update(raw.get("settings") or {})
    except (OSError, ValueError):
        pass
    if "timer" not in st:
        st["timer"] = fresh_timer(st["settings"])
    st["rev"] = 0
    st["lastEvent"] = None
    return st


state = load()


def save():
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump({k: state[k] for k in ("settings", "tasks", "activeTaskId", "history", "timer")}, f, indent=1)
    os.replace(tmp, DATA_FILE)


def changed():
    """Call with lock held."""
    state["rev"] += 1
    save()
    lock.notify_all()


def snapshot():
    out = {k: v for k, v in state.items()}
    out["serverNow"] = now_ms()
    out["clients"] = dict(clients)
    return out


# ------------------------------------------------------------------ timer logic (lock held)
def remaining(t):
    return max(0.0, (t["endAt"] - now_ms()) / 1000) if t["running"] else t["remaining"]


def next_mode(t, count_focus):
    s = state["settings"]
    if t["mode"] == "focus":
        if count_focus:
            t["cycle"] += 1
        return "long" if t["cycle"] > 0 and t["cycle"] % s["longEvery"] == 0 else "short"
    return "focus"


def set_mode(mode, auto=False):
    t = state["timer"]
    state["timer"] = fresh_timer(state["settings"], mode, t["cycle"])
    if auto:
        start()


def start():
    t = state["timer"]
    if t["running"]:
        return
    t["running"] = True
    t["endAt"] = now_ms() + int(t["remaining"] * 1000)
    if not t["startedAt"]:
        t["startedAt"] = now_ms()


def pause():
    t = state["timer"]
    if not t["running"]:
        return
    t["remaining"] = remaining(t)
    t["running"] = False


def complete():
    t, s = state["timer"], state["settings"]
    finished = t["mode"]
    entry = {"type": finished, "start": t["startedAt"] or t["endAt"] - t["total"] * 1000, "end": t["endAt"],
             "minutes": round(t["total"] / 60), "day": day_key(t["endAt"]),
             "taskId": state["activeTaskId"] if finished == "focus" else None}
    state["history"].append(entry)
    if finished == "focus" and state["activeTaskId"]:
        for task in state["tasks"]:
            if task.get("id") == state["activeTaskId"]:
                task["done_pomos"] = task.get("done_pomos", 0) + 1
    nm = next_mode(t, True)
    set_mode(nm, s["autoStartFocus"] if nm == "focus" else s["autoStartBreaks"])
    prev = state["lastEvent"]["id"] if state["lastEvent"] else 0
    state["lastEvent"] = {"id": prev + 1, "kind": "complete", "finished": finished, "next": nm, "at": now_ms()}


def ticker():
    while True:
        time.sleep(0.25)
        with lock:
            t = state["timer"]
            if t["running"] and now_ms() >= t["endAt"]:
                complete()
                changed()


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n))
        except ValueError:
            return {}

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/state":
            with lock:
                return self.send_json(snapshot())
        if url.path == "/api/health":
            return self.send_json({"ok": True})
        if url.path == "/api/events":
            return self.stream(parse_qs(url.query).get("client", ["web"])[0][:20])
        self.send_json({"error": "not found"}, 404)

    def stream(self, kind):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.close_connection = True
        with lock:
            clients[kind] = clients.get(kind, 0) + 1
            state["rev"] += 1
            lock.notify_all()
        seen = -1
        try:
            while True:
                with lock:
                    if state["rev"] == seen:
                        lock.wait(timeout=15)
                    if state["rev"] == seen:
                        msg = b": keepalive\n\n"
                    else:
                        seen = state["rev"]
                        msg = b"data: " + json.dumps(snapshot()).encode() + b"\n\n"
                self.wfile.write(msg)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            with lock:
                clients[kind] = max(0, clients.get(kind, 1) - 1)
                state["rev"] += 1
                lock.notify_all()

    def do_POST(self):
        path = urlparse(self.path).path
        data = self.body()
        with lock:
            s = state["settings"]
            if path == "/api/timer":
                a = data.get("action")
                t = state["timer"]
                if a == "start": start()
                elif a == "pause": pause()
                elif a == "toggle": pause() if t["running"] else start()
                elif a == "reset": set_mode(t["mode"])
                elif a == "skip": set_mode(next_mode(t, False))
                elif a == "mode" and data.get("mode") in ("focus", "short", "long"): set_mode(data["mode"])
                else: return self.send_json({"error": "bad action"}, 400)
            elif path == "/api/settings":
                for k, v in data.items():
                    if k not in DEFAULT_SETTINGS or type(v) is not type(DEFAULT_SETTINGS[k]) and not (
                            isinstance(v, (int, float)) and isinstance(DEFAULT_SETTINGS[k], (int, float))):
                        continue
                    if k in LIMITS:
                        lo, hi = LIMITS[k]
                        v = max(lo, min(hi, v))
                    s[k] = v
                self.adopt_durations()
            elif path == "/api/settings/reset":
                state["settings"] = dict(DEFAULT_SETTINGS)
                self.adopt_durations()
            elif path == "/api/tasks":
                if isinstance(data.get("tasks"), list):
                    state["tasks"] = data["tasks"]
                if "activeTaskId" in data:
                    state["activeTaskId"] = data["activeTaskId"]
            elif path == "/api/history/clear":
                state["history"] = []
            elif path == "/api/import":
                state["settings"] = {**DEFAULT_SETTINGS, **(data.get("settings") or {})}
                state["tasks"] = data.get("tasks") if isinstance(data.get("tasks"), list) else []
                state["history"] = data.get("history") if isinstance(data.get("history"), list) else []
                state["activeTaskId"] = data.get("activeTaskId")
                self.adopt_durations()
            else:
                return self.send_json({"error": "not found"}, 404)
            changed()
            return self.send_json(snapshot())

    @staticmethod
    def adopt_durations():
        """If the timer is idle at the start of a session, apply new lengths immediately."""
        t = state["timer"]
        if not t["running"] and t["remaining"] == t["total"]:
            state["timer"] = fresh_timer(state["settings"], t["mode"], t["cycle"])


if __name__ == "__main__":
    threading.Thread(target=ticker, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.daemon_threads = True
    print(f"Focus Pomodoro API on :{PORT}, data in {DATA_FILE}", flush=True)
    srv.serve_forever()
