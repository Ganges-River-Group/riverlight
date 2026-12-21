# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
"""Linked wave: one rainbow drawn by this app across a Razer keyboard and a Logitech mouse.

The keyboard's built-in wave runs inside its firmware, which gives no way to read its position, so
the app streams both devices from one clock instead. Positions are in keyboard columns; the mouse
zones sit just past the edge of the keyboard, so the wave carries on into them.
"""
import colorsys, ctypes, sys, threading, time

FPS = 25
MATRIX = {0x02D5: (6, 18), 0x02D7: (6, 18)}  # rows, columns
DEFAULT_MATRIX = (6, 22)
MOUSE_OFFSETS = (2, 4)       # columns past the keyboard's edge: DPI bars, then logo
IDLE_AFTER = 300             # seconds without input before the built-in effects take over
DEFAULTS = {"on": False, "speed": 5, "direction": 1, "side": "right"}


def color(x, t, cols, speed, direction):
    """Colour at column x at time t. direction 1 = left to right."""
    period = 6.0 - (max(1, min(10, speed)) - 1) * 5.0 / 9  # seconds per full pass: 6 .. 1
    phase = x / cols - (t / period) * (1 if direction == 1 else -1)
    return tuple(round(255 * c) for c in colorsys.hsv_to_rgb(phase % 1.0, 1, 1))


def mouse_columns(cols, side, zones):
    offs = [MOUSE_OFFSETS[min(i, len(MOUSE_OFFSETS) - 1)] for i in range(zones)]
    return [-1 - o if side == "left" else cols - 1 + o for o in offs]


def idle_seconds():
    """Time since the last key press or mouse movement (0 where we can't tell)."""
    if sys.platform != "darwin":
        return 0
    try:
        f = _cg().CGEventSourceSecondsSinceLastEventType
        return f(0, 0xFFFFFFFF)
    except Exception:
        return 0


def _cg(cache=[]):
    if not cache:
        lib = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        lib.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
        lib.CGEventSourceSecondsSinceLastEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        cache.append(lib)
    return cache[0]


class LinkedWave:
    def __init__(self, lock, registry, settings):
        self.lock, self.reg, self.settings = lock, registry, settings
        self.active = False      # currently drawing (on, and the computer is in use)
        self.frames = 0
        self._armed = {}         # device id -> when it was last put in streaming mode
        self._stop = threading.Event()

    def pair(self):
        kb = next((d for d in self.reg.devices.values() if d.vendor == "razer" and d.can_stream()), None)
        ms = next((d for d in self.reg.devices.values() if d.vendor == "logitech" and d.can_stream()), None)
        return kb, ms

    def available(self):
        return all(self.pair())

    def frame(self, t):
        s = self.settings()
        kb, ms = self.pair()
        if not (kb and ms):
            return
        rows, cols = MATRIX.get(kb.pid, DEFAULT_MATRIX)
        for d in (kb, ms):
            if d.id in self.reg.alerting or not self.reg.state.get(d.id, {}).get("online"):
                self._armed.pop(d.id, None)
                continue
            # repeated every second, so a device that slept or reconnected picks the wave up again
            arm = time.monotonic() - self._armed.get(d.id, -9) > 1
            try:
                if d is kb:
                    d.stream_row([color(x, t, cols, s["speed"], s["direction"]) for x in range(cols)], rows, arm)
                else:
                    pos = mouse_columns(cols, s["side"], len(d.zones()))
                    d.stream_zones([color(x, t, cols, s["speed"], s["direction"]) for x in pos], arm)
                if arm:
                    self._armed[d.id] = time.monotonic()
            except Exception:
                self._armed.pop(d.id, None)  # the monitor notices a lost device and reconnects
        self.frames += 1

    def release(self):
        """Hand both devices back to their own saved effects. Call with the lock held."""
        if self.active:
            self.active = False
            self._armed.clear()
            for d in list(self.reg.devices.values()):
                if d.id not in self.reg.alerting:
                    self.reg.reapply(d)

    def run(self):
        nxt, checked, idle = time.monotonic(), 0, False
        while not self._stop.is_set():
            now = time.monotonic()
            if now - checked > 0.5:
                checked, idle = now, idle_seconds() > IDLE_AFTER
            with self.lock:
                if self._stop.is_set():
                    break
                want = self.settings()["on"] and not idle and self.available()
                if want:
                    self.active = True
                    self.frame(now)
                else:
                    self.release()
            nxt = max(nxt + 1 / FPS, time.monotonic() + 0.005)  # always leave room for other requests
            if not want:
                nxt = time.monotonic() + 0.25
            self._stop.wait(nxt - time.monotonic())

    def stop(self):
        self._stop.set()
        with self.lock:
            self.release()
