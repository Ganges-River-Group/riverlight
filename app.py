#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
"""Riverlight - a small local dashboard for Razer and Logitech keyboards and mice.
Battery, lighting, low-battery alert, and Logitech button programming. No vendor software.
Serves http://127.0.0.1:8765 to this computer only. Runs on macOS, Windows and Linux.
"""
import json, os, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works under python -I too
import hid  # noqa: E402
import delta  # noqa: E402
from peripherals import razer, logi, sync  # noqa: E402

PORT = 8765
URL = f"http://127.0.0.1:{PORT}"
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
LOCK = threading.RLock()


def config_dir():
    if sys.platform == "darwin":
        d = os.path.expanduser("~/Library/Application Support/Riverlight")
    elif os.name == "nt":
        d = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Riverlight")
    else:
        d = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "riverlight")
    # the app used to be called Peripherals: bring its settings and mouse backups along
    old = os.path.join(os.path.dirname(d), "peripherals" if os.path.basename(d) == "riverlight" else "Peripherals")
    if os.path.isdir(old) and not os.path.exists(d):
        os.rename(old, d)
    os.makedirs(os.path.join(d, "backups"), exist_ok=True)
    return d


CFG_DIR = config_dir()
CFG_FILE = os.path.join(CFG_DIR, "settings.json")
DEFAULTS = {"lighting": {}, "razer_cache": {}, "profiles": {}, "sync": dict(sync.DEFAULTS),
            "settings": {"keep_on": True, "alert": True, "threshold": 10, "alert_all": True}}


def load_cfg():
    try:
        with open(CFG_FILE) as f:
            c = json.load(f)
        for k, v in DEFAULTS.items():
            c.setdefault(k, v)
        for k, v in DEFAULTS["settings"].items():
            c["settings"].setdefault(k, v)
        return c
    except Exception:
        return json.loads(json.dumps(DEFAULTS))


CFG = load_cfg()
DELTA = delta.Store(CFG_DIR)
REPORTS = {}  # device id -> its last compatibility report


def save_cfg():
    tmp = CFG_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(CFG, f, indent=1)
    os.replace(tmp, CFG_FILE)


def hex_rgb(s):
    s = (s or "#ffffff").lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


# ---------------- device registry + monitor ----------------
class Registry:
    def __init__(self):
        self.devices = {}        # id -> device object
        self.state = {}          # id -> {"info", "status", "error", "online"}
        self.channels = {}
        self.alerting = set()    # ids currently showing the low-battery alert
        self.last_scan = 0
        self.low = set()

    def scan(self):
        with LOCK:
            found = []
            try:
                found += razer.discover(CFG["razer_cache"], CFG["profiles"])
            except Exception as e:
                print("razer scan:", e)
            try:
                found += logi.discover(self.channels)
            except Exception as e:
                print("logitech scan:", e)
            new = {}
            for d in found:
                old = self.devices.get(d.id)
                if old is not None and getattr(old, "t", None) and old.profile == d.profile:  # keep open Razer transport
                    d = old
                elif old is not None and hasattr(old, "t"):
                    old.close()
                new[d.id] = d
            self.devices = new
            for i in list(self.state):
                if i not in new:
                    self.state.pop(i)
            for d in new.values():
                st = self.state.setdefault(d.id, {"online": False})
                try:
                    st["info"] = d.info()
                except Exception as e:
                    st["info"] = {"id": d.id, "name": d.name, "vendor": d.vendor, "kind": "device",
                                  "lighting": False, "effects": [], "zones": [], "buttons": False}
                    st["error"] = str(e)
            save_cfg()
            self.last_scan = time.time()

    def poll(self):
        with LOCK:
            for d in list(self.devices.values()):
                st = self.state[d.id]
                was_online = st.get("online")
                try:
                    st["status"] = d.status()
                    st["online"], st["error"] = True, None
                    if not was_online:  # woke up / reconnected: put the chosen lighting back
                        sync_indicators(d)
                        if d.id in self.alerting:
                            self._alert_on(d)
                        elif CFG["settings"]["keep_on"]:
                            self.reapply(d)
                except Exception as e:
                    st["online"], st["error"] = False, str(e)
            self.check_alert()

    def reapply(self, d):
        if WAVE.active:  # the linked wave is drawing; it re-arms the device itself
            return
        L = CFG["lighting"].get(d.id)
        if L and st_has_lighting(self.state.get(d.id)):
            try:
                apply_lighting(d, L)
            except Exception:
                pass

    def _alert_on(self, d):
        if st_has_lighting(self.state.get(d.id)):
            try:
                if d.vendor == "razer":
                    d.set_lighting("breathe", (255, 0, 0))
                else:
                    d.set_lighting("breathe", (255, 0, 0), zone="all", period=1000)
            except Exception:
                pass

    def check_alert(self):
        s = CFG["settings"]
        th = int(s["threshold"])
        prev_low = getattr(self, "low", set())
        low = set()
        for i, st in self.state.items():
            b = st.get("status") or {}
            if i not in self.devices or "battery" not in b:
                continue
            if b.get("charging"):
                continue
            # enter at <= threshold; leave only once charging or 3% above it (no flicker)
            if b["battery"] <= th or (i in prev_low and b["battery"] <= th + 3):
                low.add(i)
        self.low = low
        if not s["alert"] or not low:
            targets = set()
        elif s["alert_all"]:
            targets = {i for i in self.devices if st_has_lighting(self.state.get(i))}
        else:
            targets = set(low)
        for i in targets - self.alerting:
            if i in self.devices:
                self._alert_on(self.devices[i])
        for i in self.alerting - targets:
            if i in self.devices:
                self.reapply(self.devices[i])
        self.alerting = targets
        for i, st in self.state.items():
            st["alert"] = i in self.alerting
            st["low"] = i in low


def st_has_lighting(st):
    return bool(st and st.get("info", {}).get("lighting"))


def sync_indicators(d):
    """DPI bars follow the 'Keep lights on' setting."""
    if d.vendor == "logitech":
        try:
            d.set_indicators_always_on(CFG["settings"]["keep_on"])
        except Exception as e:
            print("indicators:", e)


def apply_lighting(d, L):
    d.set_lighting(L.get("effect", "static"), hex_rgb(L.get("color")), brightness=L.get("brightness"),
                   speed=L.get("speed", 5), direction=L.get("direction", 1), zone=L.get("zone", "all"))


REG = Registry()
WAVE = sync.LinkedWave(LOCK, REG, lambda: CFG["sync"])


def monitor():
    while True:
        try:
            # a scan pauses the lights for a moment, so skip it while the linked wave is running fine
            busy = WAVE.active and all(s.get("online") for s in REG.state.values())
            if time.time() - REG.last_scan > 300 and not busy:
                REG.scan()
            REG.poll()
        except Exception as e:
            print("monitor:", e)
        time.sleep(20)


# ---------------- API ----------------
def api(fn):
    try:
        with LOCK:
            return {"ok": True, **(fn() or {})}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def dev(i):
    d = REG.devices.get(i)
    if d is None:
        raise IOError("device not found - try Rescan")
    return d


def set_lighting(b):
    d = dev(b["id"])
    L = {k: b.get(k) for k in ("effect", "color", "brightness", "speed", "direction", "zone")}
    if CFG["sync"]["on"]:  # choosing an effect for one device ends the linked wave
        CFG["sync"]["on"] = False
        WAVE.release()
    apply_lighting(d, L)
    CFG["lighting"][d.id] = L
    save_cfg()
    REG.alerting.discard(d.id)
    if CFG["settings"]["keep_on"] and getattr(d, "feat", {}).get(0x8100):
        store_lighting_onboard(d, L)


def set_sync(b):
    s = dict(CFG["sync"])
    if "on" in b:
        s["on"] = bool(b["on"])
    if "speed" in b:
        s["speed"] = max(1, min(10, int(b["speed"])))
    if "direction" in b:
        s["direction"] = 2 if int(b["direction"]) == 2 else 1
    if "side" in b:
        s["side"] = "left" if b["side"] == "left" else "right"
    if s["on"] and not WAVE.available():
        raise IOError("needs a Razer keyboard and a Logitech mouse that both support live lighting")
    CFG["sync"] = s
    save_cfg()
    if not s["on"]:
        WAVE.release()


def store_lighting_onboard(d, L):
    """Logitech mice: save the lighting into the onboard profile, active and idle slots alike,
    so the firmware keeps it lit when idle and shows it without this app running."""
    eff = logi.effect_bytes(L.get("effect", "static"), hex_rgb(L.get("color")))
    zones = d.zones()
    z = L.get("zone", "all")
    try:
        p = d._profiles or d.load_profiles()
    except logi.UnknownProfile:
        return  # the lighting is applied, it just can't be stored on this model
    cur = [p["data"][208 + 11 * k:219 + 11 * k] for k in range(2)]
    new = [eff if (z in ("all", None) or int(z) == k) else cur[k] for k in range(min(2, len(zones)))]
    if new != cur[:len(new)]:
        ensure_backup(d)
        d.write_profile(lighting=new)


def ensure_backup(d):
    folder = os.path.join(CFG_DIR, "backups")
    if not any(f.startswith(d.id + "-") for f in os.listdir(folder)):
        with open(os.path.join(folder, f"{d.id}-{time.strftime('%Y%m%d-%H%M%S')}.json"), "w") as f:
            json.dump(d.backup(), f, indent=1)


def latest_backup(d):
    folder = os.path.join(CFG_DIR, "backups")
    files = sorted(f for f in os.listdir(folder) if f.startswith(d.id + "-"))
    if not files:
        raise IOError("no backup saved yet")
    with open(os.path.join(folder, files[0])) as f:  # the oldest = state before this app wrote anything
        return json.load(f)


def device_report(i):
    d = dev(i)
    REPORTS[i] = d.report()
    return {"report": REPORTS[i]}


def set_profile(b):
    """Use a proposed device profile, or drop it (profile null) to go back to the built-in one."""
    i = b["id"]
    if b.get("profile") is None:
        CFG["profiles"].pop(i, None)
    else:
        p = delta.clean_profile(b["profile"], REPORTS.get(i) or device_report(i)["report"])
        if not p or not i.startswith("razer-"):
            raise IOError("the device didn't answer for those lights")
        CFG["profiles"][i] = p
    save_cfg()
    REG.scan()
    REG.poll()


def ask_design(b):
    with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
        page = f.read()
    design, tokens = delta.design(DELTA.key(), b.get("prompt"), b.get("base"), page)
    return {"design": design, "tokens": tokens}


def ask_compat(b):
    delta.check_prompt(b.get("prompt"))
    if not DELTA.key():
        raise ValueError("add an API key first")
    with LOCK:
        report = device_report(b["id"])["report"]
    out, tokens = delta.compat(DELTA.key(), b["prompt"], report)
    return {**out, "report": report, "tokens": tokens}


def free(fn):
    """Like api(), without holding the device lock while a language model answers."""
    try:
        return {"ok": True, **fn()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def devices_payload():
    out = []
    for i, st in REG.state.items():
        out.append({**st.get("info", {}), "online": st.get("online", False), "status": st.get("status") or {},
                    "error": st.get("error"), "alert": st.get("alert", False), "low": st.get("low", False),
                    "saved": CFG["lighting"].get(i), "custom_profile": i in CFG["profiles"]})
    out.sort(key=lambda x: (x.get("vendor", ""), x.get("name", "")))
    return {"devices": out, "settings": CFG["settings"],
            "sync": {**CFG["sync"], "available": WAVE.available(), "active": WAVE.active}}


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        # a design can restyle the page but can't make it load anything from, or send anything to, another site
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            u = u._replace(path="/index.html")
        if u.path == "/api/devices":
            return self._send(200, devices_payload())
        if u.path == "/api/delta":
            return self._send(200, DELTA.public())
        if u.path == "/api/report":
            i = parse_qs(u.query).get("id", [""])[0]
            return self._send(200, api(lambda: device_report(i)))
        if u.path == "/api/buttons":
            i = parse_qs(u.query).get("id", [""])[0]
            return self._send(200, api(lambda: dev(i).get_buttons()))
        f = os.path.normpath(os.path.join(WEB, u.path.lstrip("/")))
        if f.startswith(WEB + os.sep) and os.path.isfile(f):
            types = {".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2",
                     ".png": "image/png", ".json": "application/json", ".webp": "image/webp", ".js": "text/javascript", ".css": "text/css"}
            with open(f, "rb") as fh:
                return self._send(200, fh.read(), types.get(os.path.splitext(f)[1], "application/octet-stream"))
        self._send(404, {"ok": False})

    def do_POST(self):
        if self.headers.get("Origin") not in (None, URL, f"http://localhost:{PORT}"):
            return self._send(403, {"ok": False, "error": "forbidden"})
        n = int(self.headers.get("Content-Length", 0) or 0)
        b = json.loads(self.rfile.read(n) or b"{}") if n else {}
        p = self.path
        if p == "/api/quit":
            self._send(200, {"ok": True})
            return threading.Thread(target=self.server.shutdown).start()
        if p == "/api/lighting":
            r = api(lambda: set_lighting(b))
        elif p == "/api/sync":
            r = api(lambda: set_sync(b))
        elif p == "/api/settings":
            def upd():
                s = CFG["settings"]
                for k in ("keep_on", "alert", "alert_all"):
                    if k in b:
                        s[k] = bool(b[k])
                if "threshold" in b:
                    s["threshold"] = max(1, min(90, int(b["threshold"])))
                save_cfg()
                if "keep_on" in b:
                    for d in REG.devices.values():
                        sync_indicators(d)
                REG.check_alert()
            r = api(upd)
        elif p == "/api/buttons":
            def wb():
                d = dev(b["id"])
                ensure_backup(d)
                d.write_profile(buttons=b["buttons"])
                return d.get_buttons()
            r = api(wb)
        elif p == "/api/buttons/defaults":
            def wd():
                d = dev(b["id"])
                ensure_backup(d)
                cur = d.get_buttons()
                d.write_profile(buttons=[x["default"] for x in cur["buttons"]])
                return d.get_buttons()
            r = api(wd)
        elif p == "/api/buttons/restore":
            def rs():
                d = dev(b["id"])
                d.restore(latest_backup(d))
                return d.get_buttons()
            r = api(rs)
        elif p == "/api/delta/design":
            r = free(lambda: ask_design(b))
        elif p == "/api/delta/compat":
            r = free(lambda: ask_compat(b))
        elif p == "/api/delta/profile":
            r = api(lambda: set_profile(b))
        elif p in ("/api/delta/key", "/api/delta/keep", "/api/delta/undo", "/api/delta/reset"):
            def st():
                {"key": lambda: DELTA.set_key(b.get("key")), "keep": lambda: DELTA.keep(b["design"]),
                 "undo": DELTA.undo, "reset": DELTA.reset}[p.rsplit("/", 1)[1]]()
                return DELTA.public()
            r = api(st)
        elif p == "/api/rescan":
            def sc():
                REG.scan()
                REG.poll()
            r = api(sc)
        else:
            return self._send(404, {"ok": False})
        self._send(200, r)

    def log_message(self, *a):
        pass


def open_window():
    chromes = {"darwin": ["/Applications/Google Chrome.app"],
               "win32": [os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                         os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe")]}
    for c in chromes.get(sys.platform, []):
        if os.path.exists(c):
            if sys.platform == "darwin":
                subprocess.Popen(["open", "-na", c, "--args", f"--app={URL}", "--window-size=1100,820"])
            else:
                subprocess.Popen([c, f"--app={URL}", "--window-size=1100,820"])
            return
    for c in ("google-chrome", "chromium", "chromium-browser"):
        if sys.platform.startswith("linux") and any(os.access(os.path.join(p, c), os.X_OK)
                                                    for p in os.environ.get("PATH", "").split(":")):
            subprocess.Popen([c, f"--app={URL}", "--window-size=1100,820"])
            return
    webbrowser.open(URL)


if __name__ == "__main__":
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:  # already running: just show it
        open_window()
        sys.exit(0)
    print(f"Riverlight: {URL}")
    REG.scan()
    threading.Thread(target=monitor, daemon=True).start()
    threading.Thread(target=WAVE.run, daemon=True).start()
    if "--no-window" not in sys.argv:
        threading.Timer(0.3, open_window).start()
    srv.serve_forever()
    WAVE.stop()  # leave both devices on their own effects
