"""Alarm sounds, synthesised once into WAV files in the cache and played with the system's player."""
import logging
import math
import shutil
import struct
import subprocess
import threading
import wave

from .. import paths

log = logging.getLogger(__name__)

# name -> [(frequency Hz, start s, duration s, amplitude)]
SOUNDS = {
    "bell":    [(f, t, d, a) for t in (0, 0.9, 1.8) for f, d, a in ((880, 1.4, 1), (1320, 1.0, .4), (2200, .5, .15))],
    "chime":   [(f, i * .18, 1.2, .8) for i, f in enumerate((523.25, 659.25, 783.99, 1046.5))],
    "digital": [(2000, r * .8 + i * .12, .07, .5) for r in range(3) for i in range(4)],
    "soft":    [(392, 0, 1.6, .7), (587.33, .35, 1.8, .6)],
    "gong":    [(110, 0, 4, 1), (220, 0, 3, .5), (331, 0, 2.2, .25)],
}
PLAYERS = ("paplay", "pw-play", "aplay")


def write_wav(path, notes, volume, rate=44100):
    length = max(start + dur for _, start, dur, _ in notes) + 0.1
    buf = [0.0] * int(rate * length)
    for freq, start, dur, amp in notes:
        s0 = int(start * rate)
        for i in range(int(dur * rate)):
            t = i / rate
            env = min(1.0, t / 0.01) * math.exp(-5 * t / dur)
            buf[s0 + i] += amp * env * math.sin(2 * math.pi * freq * t)
    peak = max(1e-9, max(abs(x) for x in buf))
    g = (volume / 100) * 0.8 / peak
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x * g)) * 32767)) for x in buf))


def play_sound(name, volume):
    """Play alarm `name` at `volume` (0-100) without blocking the UI."""
    if name == "none" or volume <= 0:
        return
    notes = SOUNDS.get(name, SOUNDS["bell"])
    vol = int(volume // 10 * 10)
    path = paths.cache_dir() / f"{name}-{vol}.wav"

    def run():
        try:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                write_wav(path, notes, vol)
            for player in PLAYERS:
                if shutil.which(player):
                    subprocess.run([player, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
            log.info("No audio player found (tried %s)", ", ".join(PLAYERS))
        except Exception:
            log.exception("Playing %s failed", name)
    threading.Thread(target=run, daemon=True).start()
