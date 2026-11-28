"""The Pomodoro rules: timer state machine plus the actions the UI can request.

`Pomodoro.post(path, body)` is the app's single write API (the UI never edits the state directly).
It returns the set of SECTIONS that changed, so the caller knows what to persist; an empty set means the
request was ignored. `tick()` must be called regularly (the service does it every 250 ms) to finish
sessions on time.

    core = Pomodoro()
    core.post("timer", {"action": "start"})
    core.post("settings", {"focusMin": 50})
    core.post("tasks", {"tasks": [...], "activeTaskId": "abc"})
    core.post("collection", {"key": "notes", "items": [...]})
"""
import copy

from .model import COLLECTIONS, DEFAULT_SETTINGS, MODES, SECTIONS, adopt, clean_setting, day_key, empty_state, fresh_timer, now_ms


class Pomodoro:
    def __init__(self, state=None, clock=now_ms):
        self.clock = clock
        self.state = adopt(empty_state(), state) if state is not None else empty_state()
        self.last_event = None          # {"id", "kind": "complete", "finished", "next", "at"}

    # ------------------------------------------------------------------ read
    @property
    def settings(self):
        return self.state["settings"]

    @property
    def timer(self):
        return self.state["timer"]

    def remaining(self):
        t = self.timer
        return max(0.0, (t["endAt"] - self.clock()) / 1000) if t["running"] else t["remaining"]

    def snapshot(self):
        """A deep copy for the UI, plus the clock reading it was taken at."""
        out = copy.deepcopy(self.state)
        out["serverNow"] = self.clock()
        out["lastEvent"] = dict(self.last_event) if self.last_event else None
        out["clients"] = {}
        return out

    def export(self):
        return copy.deepcopy(self.state)

    # ------------------------------------------------------------------ write
    def post(self, path, body=None):
        body = body or {}
        st, t = self.state, self.timer
        if path == "timer":
            a = body.get("action")
            if a == "start":
                self._start()
            elif a == "pause":
                self._pause()
            elif a == "toggle":
                self._pause() if t["running"] else self._start()
            elif a == "reset":
                self._set_mode(t["mode"])
            elif a == "skip":
                self._set_mode(self._next_mode(False))
            elif a == "mode" and body.get("mode") in MODES:
                self._set_mode(body["mode"])
            else:
                return set()
            return {"timer"}
        if path == "settings":
            for k, v in body.items():
                v = clean_setting(k, v)
                if v is not None:
                    self.settings[k] = v
            self._adopt_durations()
            return {"settings", "timer"}
        if path == "settings/reset":
            st["settings"] = dict(DEFAULT_SETTINGS)
            self._adopt_durations()
            return {"settings", "timer"}
        if path == "tasks":
            changed = set()
            if isinstance(body.get("tasks"), list):
                st["tasks"] = copy.deepcopy(body["tasks"])
                changed.add("tasks")
            if "activeTaskId" in body:
                st["activeTaskId"] = body["activeTaskId"]
                changed.add("activeTaskId")
            return changed or {"tasks"}
        if path == "collection":
            if body.get("key") in COLLECTIONS and isinstance(body.get("items"), list):
                st[body["key"]] = copy.deepcopy(body["items"])
                return {body["key"]}
            return set()
        if path == "history/clear":
            st["history"] = []
            return {"history"}
        if path == "import":
            adopt(st, body)
            self._adopt_durations()
            return set(SECTIONS)
        return set()

    def tick(self):
        """Finish the running session if its time is up. Returns the changed sections."""
        t = self.timer
        if t["running"] and self.clock() >= t["endAt"]:
            self._complete()
            return {"timer", "history", "tasks"}
        return set()

    # ------------------------------------------------------------------ timer internals
    def _next_mode(self, count_focus):
        t, s = self.timer, self.settings
        if t["mode"] == "focus":
            if count_focus:
                t["cycle"] += 1
            return "long" if t["cycle"] > 0 and t["cycle"] % s["longEvery"] == 0 else "short"
        return "focus"

    def _set_mode(self, mode, auto=False):
        self.state["timer"] = fresh_timer(self.settings, mode, self.timer["cycle"])
        if auto:
            self._start()

    def _start(self):
        t = self.timer
        if t["running"]:
            return
        t["running"] = True
        t["endAt"] = self.clock() + int(t["remaining"] * 1000)
        if not t["startedAt"]:
            t["startedAt"] = self.clock()

    def _pause(self):
        t = self.timer
        if t["running"]:
            t["remaining"] = self.remaining()
            t["running"] = False

    def _adopt_durations(self):
        """New lengths apply straight away to a timer that hasn't been started yet."""
        t = self.timer
        if not t["running"] and t["remaining"] == t["total"]:
            self.state["timer"] = fresh_timer(self.settings, t["mode"], t["cycle"])

    def _complete(self):
        st, t, s = self.state, self.timer, self.settings
        finished = t["mode"]
        st["history"].append({
            "type": finished, "start": t["startedAt"] or t["endAt"] - t["total"] * 1000, "end": t["endAt"],
            "minutes": round(t["total"] / 60), "day": day_key(t["endAt"]),
            "taskId": st["activeTaskId"] if finished == "focus" else None})
        if finished == "focus" and st["activeTaskId"]:
            for task in st["tasks"]:
                if task.get("id") == st["activeTaskId"]:
                    task["done_pomos"] = task.get("done_pomos", 0) + 1
        nm = self._next_mode(True)
        self._set_mode(nm, s["autoStartFocus"] if nm == "focus" else s["autoStartBreaks"])
        prev = self.last_event["id"] if self.last_event else 0
        self.last_event = {"id": prev + 1, "kind": "complete", "finished": finished, "next": nm, "at": self.clock()}
