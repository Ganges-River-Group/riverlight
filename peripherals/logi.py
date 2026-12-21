# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
# Protocol details and tables from Solaar (GPL-2.0-or-later), libratbag (MIT) and
# cvuchener/hidpp (GPL-3.0-or-later). See NOTICE.
"""Logitech HID++ 2.0 devices (keyboards and mice, via LIGHTSPEED/Unifying/Bolt receivers,
USB cable or Bluetooth). Protocol details from Solaar and libratbag.

Features used:
  0x0005 name/type          0x1000/0x1001/0x1004 battery
  0x1300 indicator LEDs (DPI bars)
  0x8070/0x8071 lighting    0x8100 onboard profiles (button programming, stored lighting)
"""
import ctypes, struct, sys, time
import hid

VID = 0x046D
if sys.platform == "darwin":  # share the receiver with macOS instead of trying to own it
    ctypes.CDLL(hid.__file__).hid_darwin_set_open_exclusive(0)

SWID = 0x0A
STREAM_SWID = 0x0B  # tags live frames, so their answers are never mistaken for a normal reply
VOLT_CURVE = [(4186, 100), (4067, 90), (3989, 80), (3922, 70), (3859, 60), (3811, 50), (3778, 40),
              (3751, 30), (3717, 20), (3671, 10), (3646, 5), (3579, 2), (3500, 0)]
EFFECT_ID = {"off": 0x00, "static": 0x01, "cycle": 0x03, "breathe": 0x0A}
DEVICE_KIND = {0: "keyboard", 1: "remote", 2: "numpad", 3: "mouse", 4: "trackpad", 5: "trackball",
               6: "presenter", 7: "receiver", 8: "headset", 9: "webcam", 10: "steering wheel",
               11: "joystick", 12: "gamepad", 13: "dock", 14: "speaker", 15: "microphone"}

# ---- button action catalogue (onboard profiles), shared with the UI ----
FUNCTIONS = {0x01: "Wheel tilt left", 0x02: "Wheel tilt right", 0x03: "DPI up", 0x04: "DPI down",
             0x05: "DPI cycle", 0x06: "DPI default", 0x07: "DPI shift (sniper)", 0x08: "Next profile",
             0x09: "Previous profile", 0x0A: "Cycle profile", 0x0B: "G-Shift", 0x0C: "Show battery",
             0x10: "Scroll down", 0x11: "Scroll up"}
MOUSE_BUTTONS = {0x0001: "Left click", 0x0002: "Right click", 0x0004: "Middle click",
                 0x0008: "Back", 0x0010: "Forward"}
CONSUMER = {0x00CD: "Play / Pause", 0x00B5: "Next track", 0x00B6: "Previous track", 0x00B7: "Stop",
            0x00E9: "Volume up", 0x00EA: "Volume down", 0x00E2: "Mute", 0x006F: "Brightness up",
            0x0070: "Brightness down", 0x0223: "Browser home", 0x0224: "Browser back",
            0x0225: "Browser forward", 0x0221: "Search", 0x0192: "Calculator"}


def _keys():
    k = {0x04 + i: chr(ord("A") + i) for i in range(26)}
    k.update({0x1E + i: str((i + 1) % 10) for i in range(10)})
    k.update({0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space", 0x2D: "-",
              0x2E: "=", 0x2F: "[", 0x30: "]", 0x31: "\\", 0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",",
              0x37: ".", 0x38: "/", 0x39: "Caps Lock", 0x46: "Print Screen", 0x47: "Scroll Lock",
              0x48: "Pause", 0x49: "Insert", 0x4A: "Home", 0x4B: "Page Up", 0x4C: "Delete", 0x4D: "End",
              0x4E: "Page Down", 0x4F: "Right", 0x50: "Left", 0x51: "Down", 0x52: "Up"})
    k.update({0x3A + i: f"F{i + 1}" for i in range(12)})
    k.update({0x68 + i: f"F{i + 13}" for i in range(12)})
    return k


KEYS = _keys()
MODIFIERS = {0x01: "Ctrl", 0x02: "Shift", 0x04: "Alt/Option", 0x08: "Cmd/Win"}


def crc16(data):
    c = 0xFFFF
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) if c & 0x8000 else c << 1
        c &= 0xFFFF
    return c


def describe_button(b):
    """4 raw bytes -> {type, ...} the UI understands."""
    b = bytes(b)
    beh = b[0] >> 4
    if beh == 0x8:
        t = b[1]
        if t == 0x01:
            return {"type": "mouse", "value": (b[2] << 8) | b[3]}
        if t == 0x02:
            return {"type": "key", "mods": b[2], "value": b[3]}
        if t == 0x03:
            return {"type": "media", "value": (b[2] << 8) | b[3]}
        return {"type": "none"}
    if beh == 0x9:
        return {"type": "function", "value": b[1]}
    if b == b"\xff\xff\xff\xff":
        return {"type": "none"}
    return {"type": "macro", "raw": b.hex()}  # macros are kept as-is


def encode_button(a):
    t = a.get("type")
    v = int(a.get("value", 0))
    if t == "mouse":
        return bytes([0x80, 0x01, v >> 8, v & 0xFF])
    if t == "key":
        return bytes([0x80, 0x02, int(a.get("mods", 0)) & 0x0F, v & 0xFF])
    if t == "media":
        return bytes([0x80, 0x03, v >> 8, v & 0xFF])
    if t == "function":
        return bytes([0x90, v & 0xFF, 0xFF, 0x00])
    if t == "macro":
        return bytes.fromhex(a["raw"])
    return bytes([0x80, 0x00, 0xFF, 0xFF])  # disabled


def effect_bytes(effect, rgb, period=3000):
    """11-byte LED effect (ID + 10 params), the layout shared by 0x8070/0x8071 and profiles."""
    r, g, b = rgb
    p = [0] * 10
    eid = EFFECT_ID[effect]
    if eid == 0x01:
        p[0:3] = [r, g, b]
    elif eid == 0x0A:
        p[0:3], p[3:5], p[6] = [r, g, b], [period >> 8, period & 0xFF], 100
    elif eid == 0x03:
        p[5:7], p[7] = [period >> 8, period & 0xFF], 100
    return bytes([eid] + p)


class UnknownProfile(IOError):
    pass


class Channel:
    """One opened HID++ interface: a receiver, or a directly connected device."""

    def __init__(self, path, receiver):
        self.path, self.receiver = path, receiver
        self.h = hid.device()
        self.h.open_path(path)

    def request(self, dev, fidx, fn, params=b"", timeout=1.5):
        msg = bytes([0x11, dev, fidx, (fn << 4) | SWID]) + bytes(params)
        self.h.write(msg + bytes(20 - len(msg)))
        end = time.time() + timeout
        while time.time() < end:
            r = bytes(self.h.read(20, 150))
            if len(r) < 5 or r[1] != dev:
                continue
            if r[2] == fidx and r[3] == ((fn << 4) | SWID):
                return r[4:]
            if r[2] == 0xFF and r[3] == fidx:
                raise IOError(f"device error {r[5]:#x}")
            if r[2] == 0x8F and r[3] == fidx:  # HID++ 1.0 error: nobody at this index / asleep
                raise IOError("offline")
        raise IOError("no response - move the device to wake it")

    def send(self, dev, fidx, fn, params=b""):
        """Fire and forget, for live lighting."""
        msg = bytes([0x11, dev, fidx, (fn << 4) | STREAM_SWID]) + bytes(params)
        self.h.write(msg + bytes(20 - len(msg)))

    def drain(self):
        for _ in range(16):
            if not self.h.read(20, 1):
                break

    def close(self):
        try:
            self.h.close()
        except Exception:
            pass


class LogiDevice:
    vendor = "logitech"

    def __init__(self, ch, index, name, kind, features, uid):
        self.ch, self.index, self.name, self.kind, self.feat = ch, index, name, kind, features
        self.id = f"logi-{uid}"
        self._zones = None
        self._profiles = None

    def req(self, fid, fn, *params):
        if fid not in self.feat:
            raise IOError("feature not supported")
        return self.ch.request(self.index, self.feat[fid], fn, bytes(params))

    # ---- info / status ----
    def info(self):
        led = self.led_feature()
        zones = []
        if led:
            try:
                zones = [{"index": i, "name": z["name"]} for i, z in enumerate(self.zones())]
            except IOError:
                pass
        return {"id": self.id, "vendor": "logitech", "name": self.name, "kind": self.kind,
                "battery_supported": any(f in self.feat for f in (0x1000, 0x1001, 0x1004)),
                "lighting": bool(led), "effects": ["static", "breathe", "cycle", "off"] if led else [],
                "zones": zones, "wave_speed": False, "buttons": 0x8100 in self.feat}

    def report(self):
        """Read-only summary for working out support; leaves out the unit id."""
        i = self.info()
        return {"vendor": "logitech", "name": self.name, "kind": self.kind,
                "features": sorted(f"0x{f:04x}" for f in self.feat),
                **{k: i[k] for k in ("lighting", "zones", "buttons", "battery_supported")}}

    def status(self):
        if 0x1004 in self.feat:
            r = self.req(0x1004, 1)
            return {"battery": r[0], "charging": r[2] in (1, 2, 3)}
        if 0x1000 in self.feat:
            r = self.req(0x1000, 0)
            return {"battery": r[0], "charging": r[2] in (1, 2, 3, 4)}
        if 0x1001 in self.feat:
            r = self.req(0x1001, 0)
            mv = int.from_bytes(r[0:2], "big")
            pct = 100 if mv >= VOLT_CURVE[0][0] else 0
            for (v1, p1), (v2, p2) in zip(VOLT_CURVE, VOLT_CURVE[1:]):
                if v2 <= mv < v1:
                    pct = round(p2 + (mv - v2) * (p1 - p2) / (v1 - v2))
            return {"battery": pct, "charging": bool(r[2] & 0x80), "millivolts": mv}
        self.req(0x0000 if 0x0000 in self.feat else 0x0001, 0)  # liveness check
        return {}

    # ---- lighting ----
    def led_feature(self):
        return 0x8071 if 0x8071 in self.feat else 0x8070 if 0x8070 in self.feat else None

    def zones(self):
        if self._zones is None:
            f = self.led_feature()
            names = {1: "primary", 2: "logo", 3: "left side", 4: "right side", 5: "combined"}
            zones = []
            if f == 0x8070:
                n = self.req(f, 0)[0]
                for z in range(n):
                    zi = self.req(f, 1, z, 0xFF, 0)
                    loc, cnt = struct.unpack("!HB", zi[1:4])
                    effs = {int.from_bytes(self.req(f, 2, z, e, 0)[2:4], "big"): e for e in range(cnt)}
                    zones.append({"name": names.get(loc, f"zone {z + 1}"), "effects": effs})
            else:
                n = self.req(f, 0, 0xFF, 0xFF, 0)[2]
                for z in range(n):
                    zi = self.req(f, 0, z, 0xFF, 0)
                    loc, cnt = struct.unpack("!HB", zi[2:5])
                    effs = {int.from_bytes(self.req(f, 0, z, e, 0)[2:4], "big"): e for e in range(cnt)}
                    zones.append({"name": names.get(loc, f"zone {z + 1}"), "effects": effs})
            self._zones = zones
        return self._zones

    def set_lighting(self, effect, rgb=(255, 255, 255), zone="all", period=3000, **_):
        f = self.led_feature()
        if not f:
            raise IOError("this device has no lighting control")
        zones = self.zones()
        if f == 0x8070:
            self.req(f, 8, 1)  # software control of the LEDs
        else:
            self.req(f, 5, 0x01, 0x03, 0x04)  # SetSWControl(mode 3, flags)
        eb = effect_bytes(effect, rgb, period)
        for z in (range(len(zones)) if zone in ("all", None) else [int(zone)]):
            idx = zones[z]["effects"].get(eb[0])
            if idx is None:
                continue
            if f == 0x8070:
                self.req(f, 3, z, idx, *eb[1:])
            else:
                self.req(f, 1, z, idx, *eb[1:], 0x01)

    def can_stream(self):
        return self.kind == "mouse" and 0x8070 in self.feat

    def stream_zones(self, colors, arm=False):
        """Show one colour per zone right now, without saving anything on the mouse."""
        i, zones = self.feat[0x8070], self.zones()
        if arm:
            self.ch.send(self.index, i, 8, bytes([1]))  # software control of the LEDs
        for z, rgb in enumerate(colors):
            idx = zones[z]["effects"].get(0x01)
            if idx is not None:
                self.ch.send(self.index, i, 3, bytes([z, idx, *rgb]))
        self.ch.drain()

    def set_indicators_always_on(self, on):
        """DPI indicator bars: always on, or automatic (firmware turns them off after a while).
        The mouse stores this itself, so it is only written when it differs."""
        if 0x1300 not in self.feat:
            return
        want = 0x02 if on else 0x04  # 1 = always off, 2 = always on, 4 = automatic
        for i in range(self.req(0x1300, 0)[0]):
            info = self.req(0x1300, 1, i)
            if info[1] == 0x02 and info[5] & want and self.req(0x1300, 6, i)[1] != want:  # type 2 = DPI
                self.req(0x1300, 7, i, want)

    # ---- onboard profiles (button programming) ----
    def _ob_info(self):
        r = self.req(0x8100, 0)
        mem, fmt, macro, count, _oob, buttons, sectors, size, shift = struct.unpack("!BBBBBBBHB", r[:10])
        # the layouts libratbag knows; anything else could be corrupted by a write, so leave it alone
        if mem != 1 or fmt not in (1, 2, 3, 4, 5) or macro != 1 or size < 254:
            raise UnknownProfile(f"this device stores its profiles in a format this app doesn't know "
                                 f"({mem}/{fmt}/{macro}, {size} bytes), so it won't change them")
        return {"count": count, "buttons": buttons, "sectors": sectors, "size": size,
                "gbuttons": buttons if shift & 3 == 2 else 0}

    def read_sector(self, sector, size):
        out, o = b"", 0
        while o < size - 15:
            out += self.req(0x8100, 5, sector >> 8, sector & 0xFF, o >> 8, o & 0xFF)
            o += 16
        last = self.req(0x8100, 5, sector >> 8, sector & 0xFF, (size - 16) >> 8, (size - 16) & 0xFF)
        return out + last[16 + o - size:]

    def write_sector(self, sector, data):
        size = len(data)
        self.req(0x8100, 6, sector >> 8, sector & 0xFF, 0, 0, size >> 8, size & 0xFF)
        padded = data + b"\xff" * (-size % 16)
        for o in range(0, len(padded), 16):
            self.req(0x8100, 7, *padded[o:o + 16])
        self.req(0x8100, 8)

    @staticmethod
    def _valid(sector):
        return sector[:2] not in (b"\xff\xff", b"\x00\x00") and crc16(sector[:-2]) == int.from_bytes(sector[-2:], "big")

    @staticmethod
    def _entries(header):
        out = []
        for i in range(0, len(header) - 4, 4):
            sec = int.from_bytes(header[i:i + 2], "big")
            if sec == 0xFFFF:
                break
            out.append((sec, header[i + 2]))
        return out

    def load_profiles(self):
        """Returns the active profile, where it lives, and the factory (ROM) copy for defaults."""
        info = self._ob_info()
        size = info["size"]
        rom_header = self.read_sector(0x0100, size)
        rom_entries = self._entries(rom_header)
        rom = {sec: self.read_sector(sec, size) for sec, _ in rom_entries}
        ram_header = self.read_sector(0x0000, size)
        in_ram = self._valid(ram_header)
        current = int.from_bytes(self.req(0x8100, 4)[0:2], "big")
        if in_ram:
            entries = self._entries(ram_header)
            secs = [s for s, _ in entries]
            sector = current if current in secs else secs[0]
            data = self.read_sector(sector, size)
        else:
            entries, sector = rom_entries, rom_entries[0][0]
            data = rom[sector]
        default = rom.get(rom_entries[0][0]) if rom_entries else data
        self._profiles = {"info": info, "in_ram": in_ram, "sector": sector, "data": data,
                          "entries": entries, "rom": rom, "rom_entries": rom_entries,
                          "ram_header": ram_header, "default": default}
        return self._profiles

    def get_buttons(self):
        p = self.load_profiles()
        n, data, dflt = p["info"]["buttons"], p["data"], p["default"]
        out = []
        for i in range(n):
            cur, d = data[32 + 4 * i:36 + 4 * i], dflt[32 + 4 * i:36 + 4 * i]
            out.append({"index": i, "action": describe_button(cur), "default": describe_button(d)})
        return {"buttons": out, "source": "custom" if p["in_ram"] else "factory",
                "catalog": {"function": FUNCTIONS, "mouse": MOUSE_BUTTONS, "media": CONSUMER,
                            "key": KEYS, "mods": MODIFIERS}}

    def backup(self):
        """Every writable sector as hex, so a restore puts back exactly what was there."""
        p = self._profiles or self.load_profiles()
        size = p["info"]["size"]
        secs = {0: p["ram_header"].hex()}
        for s, _ in self._entries(p["ram_header"]) if p["in_ram"] else []:
            if s < p["info"]["sectors"]:
                secs[s] = self.read_sector(s, size).hex()
        return {"device": self.name, "size": size, "sectors": secs, "time": time.strftime("%Y-%m-%d %H:%M:%S")}

    def restore(self, backup):
        for s, hx in backup["sectors"].items():
            self.write_sector(int(s), bytes.fromhex(hx))
        self._reload()

    def _reload(self):
        p = self.load_profiles()
        self.req(0x8100, 3, p["sector"] >> 8, p["sector"] & 0xFF)

    def write_profile(self, buttons=None, lighting=None):
        """buttons: list of actions (None = keep). lighting: per-zone 11-byte effects to store,
        copied into the idle slots too so the firmware does not dim them when the mouse is idle."""
        p = self.load_profiles()
        info, size = p["info"], p["info"]["size"]
        data = bytearray(p["data"])
        if buttons is not None:
            for i, a in enumerate(buttons[:info["buttons"]]):
                if a is not None:
                    data[32 + 4 * i:36 + 4 * i] = encode_button(a)
        if lighting is not None:
            for z, eff in enumerate(lighting[:2]):
                data[208 + 11 * z:219 + 11 * z] = eff
                data[208 + 11 * (z + 2):219 + 11 * (z + 2)] = eff  # idle / power-save slot
        data[18:20] = ((int.from_bytes(data[18:20], "little") + 1) & 0xFFFF).to_bytes(2, "little")  # write count
        data[-2:] = crc16(bytes(data[:-2])).to_bytes(2, "big")
        if p["in_ram"] and p["sector"] < info["sectors"]:
            self.write_sector(p["sector"], bytes(data))
        else:
            # first edit: copy the factory profiles into writable sectors 1..n, then point the
            # directory (sector 0) at them. The factory ROM itself is never touched.
            entries = []
            for i, (rs, enabled) in enumerate(p["rom_entries"] or [(p["sector"], 1)], start=1):
                blob = bytearray(data if rs == p["sector"] else p["rom"][rs])
                blob[-2:] = crc16(bytes(blob[:-2])).to_bytes(2, "big")
                self.write_sector(i, bytes(blob))
                entries.append((i, enabled))
            header = bytearray(b"\xff" * size)
            o = 0
            for s, en in entries:
                header[o:o + 4] = bytes([s >> 8, s & 0xFF, en, 0])
                o += 4
            header[o:o + 4] = b"\xff\xff\x00\x00"
            header[-2:] = crc16(bytes(header[:-2])).to_bytes(2, "big")
            self.write_sector(0, bytes(header))
        self._reload()


# ---- discovery ----
def _hidpp_paths():
    seen, out = set(), []
    for e in hid.enumerate(VID):
        long_ok = (e["usage_page"] == 0xFF00 and e["usage"] == 0x0002) or \
                  (e["usage_page"] == 0xFF43 and e["usage"] == 0x0202)
        if long_ok and e["path"] not in seen:
            seen.add(e["path"])
            name = (e["product_string"] or "").lower()
            out.append((e["path"], "receiver" in name, e))
    return out


def _probe(ch, index):
    try:
        ch.request(index, 0x00, 1, timeout=0.6)  # root ping
    except IOError:
        return None
    feats = {0x0000: 0}

    def fidx(fid):
        r = ch.request(index, 0x00, 0, bytes([fid >> 8, fid & 0xFF]))
        return r[0] or None

    for fid in (0x0005, 0x1000, 0x1001, 0x1004, 0x1300, 0x8070, 0x8071, 0x8100, 0x0003):
        i = fidx(fid)
        if i:
            feats[fid] = i
    name, kind, uid = f"Logitech device {index}", "device", f"{index}"
    if 0x0005 in feats:
        n = ch.request(index, feats[0x0005], 0)[0]
        s = b""
        while len(s) < n:
            s += ch.request(index, feats[0x0005], 1, bytes([len(s)]))
        name = s[:n].decode(errors="ignore").strip()
        kind = DEVICE_KIND.get(ch.request(index, feats[0x0005], 2)[0], "device")
    if 0x0003 in feats:  # firmware info: unit id makes a stable key
        try:
            uid = ch.request(index, feats[0x0003], 0)[1:5].hex()
        except IOError:
            pass
    return feats, name, kind, uid


def discover(channels):
    """channels: dict path->Channel reused between scans. Returns LogiDevices."""
    found = []
    for path, is_receiver, _e in _hidpp_paths():
        try:
            ch = channels.get(path) or Channel(path, is_receiver)
        except Exception:
            continue
        channels[path] = ch
        for index in (range(1, 7) if is_receiver else [0xFF]):
            try:
                r = _probe(ch, index)
            except Exception:
                r = None
            if r:
                feats, name, kind, uid = r
                found.append(LogiDevice(ch, index, name, kind, feats, uid))
    return found
