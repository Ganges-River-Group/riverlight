# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
# Protocol details from openrazer (GPL-2.0-or-later). See NOTICE.
"""Razer keyboards (and best-effort other Razer devices), protocol from openrazer.

Every Razer command is a 90-byte report. The transaction id and the USB interface that accepts
commands differ per model, so instead of a model table we probe once with a harmless
"get firmware version" request and remember what answered.

Transport per OS:
  macOS   - USB control transfers through libusb without claiming the interface; macOS otherwise
            blocks keyboard HID interfaces unless the app has Input Monitoring permission.
  Linux   - hidraw feature reports (needs the udev rule in platform/linux).
  Windows - HID feature reports; hidapi falls back to a zero-access handle for keyboards.
"""
import array, json, os, sys, time
import hid

VID = 0x1532
TXN_IDS = (0x1F, 0x3F, 0x9F, 0xFF, 0x08)
VARSTORE, BACKLIGHT = 0x01, 0x05
LED_NAMES = {0x00: "whole device", 0x01: "scroll wheel", 0x04: "logo", 0x05: "backlight", 0x10: "right side", 0x11: "left side"}
OK, BUSY, FAIL, TIMEOUT, UNSUPPORTED = 0x02, 0x01, 0x03, 0x04, 0x05


def known_devices():
    """product id -> {"kind", "leds"} from the compatible-device list."""
    if not _KNOWN:
        f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "devices.json")
        try:
            with open(f, encoding="utf-8") as fh:
                for d in json.load(fh):
                    if d["brand"] == "Razer":
                        _KNOWN.update({int(i, 16): d for i in d["ids"]})
        except (OSError, ValueError) as e:
            print("device list:", e)
            _KNOWN[-1] = {}
    return _KNOWN


_KNOWN = {}


def packet(txn, cls, cid, size, args=()):
    r = bytearray(90)
    r[1], r[5], r[6], r[7] = txn, size, cls, cid
    r[8:8 + len(args)] = bytes(args)
    crc = 0
    for b in r[2:88]:
        crc ^= b
    r[88] = crc
    return r


class _UsbCtrl:  # macOS
    _backend = None

    def __init__(self, pid, index):
        import usb.core
        if _UsbCtrl._backend is None:
            import libusb_package
            _UsbCtrl._backend = libusb_package.get_libusb1_backend()
        self.dev = usb.core.find(idVendor=VID, idProduct=pid, backend=_UsbCtrl._backend)
        if self.dev is None:
            raise IOError("not connected")
        self.dev._ctx.managed_open()
        self.index = index

    def xfer(self, pkt):
        be, h = _UsbCtrl._backend, self.dev._ctx.handle
        be.ctrl_transfer(h, 0x21, 0x09, 0x300, self.index, array.array("B", pkt), 1000)
        time.sleep(0.008)
        buf = array.array("B", bytes(90))
        be.ctrl_transfer(h, 0xA1, 0x01, 0x300, self.index, buf, 1000)
        return bytes(buf)

    def send(self, pkt):
        _UsbCtrl._backend.ctrl_transfer(self.dev._ctx.handle, 0x21, 0x09, 0x300, self.index,
                                        array.array("B", pkt), 200)

    def close(self):
        try:
            import usb.util
            usb.util.dispose_resources(self.dev)
        except Exception:
            pass


class _HidFeature:  # Linux / Windows
    def __init__(self, path):
        self.h = hid.device()
        self.h.open_path(path)

    def xfer(self, pkt):
        self.h.send_feature_report(b"\x00" + bytes(pkt))
        time.sleep(0.008)
        r = bytes(self.h.get_feature_report(0, 91))
        return r[1:] if len(r) == 91 else r

    def send(self, pkt):
        self.h.send_feature_report(b"\x00" + bytes(pkt))

    def close(self):
        self.h.close()


class RazerDevice:
    vendor = "razer"

    def __init__(self, pid, name, hid_entries, cache, profile=None):
        known = known_devices().get(pid, {})
        self.profile = profile
        self.kind = (profile or known).get("kind", "keyboard")
        # lighting is addressed per LED id: one for a keyboard, often several on a mouse
        self.leds = list((profile or known).get("leds") or [BACKLIGHT])
        self.pid, self.name, self.entries, self.cache = pid, name, hid_entries, cache
        self.id = f"razer-{pid:04x}"
        self.t = None
        self.txn = None
        self.caps = None

    # ---- transport + probing ----
    def _candidates(self):
        if sys.platform == "darwin":
            ifaces = sorted({e["interface_number"] for e in self.entries if e["interface_number"] >= 0})
            return [("usb", i) for i in ifaces]
        seen, out = set(), []
        for e in self.entries:
            if e["path"] not in seen:
                seen.add(e["path"])
                out.append(("hid", e["path"]))
        return out

    def _open(self, kind, where):
        return _UsbCtrl(self.pid, where) if kind == "usb" else _HidFeature(where)

    def _try(self, t, txn, cls, cid, size, args=()):
        r = t.xfer(packet(txn, cls, cid, size, args))
        return r if (r[0] == OK and r[1] == txn and r[6] == cls and r[7] == cid) else None

    def connect(self):
        if self.t:
            return
        key = f"{self.pid:04x}"
        known = self.cache.get(key)
        if known and known.get("leds", [BACKLIGHT]) != self.leds:  # its profile changed: look again
            known = None
        cands = self._candidates()
        if known:  # remembered from an earlier probe
            kind, where = known["kind"], known["where"]
            where = where if kind == "usb" else next((p for k, p in cands if str(p) == where), None)
            if where is not None:
                try:
                    t = self._open(kind, where)
                    if self._try(t, known["txn"], 0x00, 0x81, 2):
                        self.t, self.txn, self.caps = t, known["txn"], known["caps"]
                        return
                    t.close()
                except Exception:
                    pass
        for kind, where in cands:
            try:
                t = self._open(kind, where)
            except Exception:
                continue
            for txn in TXN_IDS:
                try:
                    if self._try(t, txn, 0x00, 0x81, 2):
                        self.t, self.txn = t, txn
                        self.caps = self._probe_caps()
                        self.cache[key] = {"kind": kind, "where": where if kind == "usb" else str(where),
                                           "txn": txn, "caps": self.caps, "leds": self.leds}
                        return
                except Exception:
                    break
            t.close()
        raise IOError("no response (asleep, or not a supported Razer device)")

    def _probe_caps(self):
        caps = {"battery": False, "led": None}
        if self._try(self.t, self.txn, 0x0F, 0x84, 3, (VARSTORE, self.leds[0])):
            caps["led"] = "extended"
        elif self._try(self.t, self.txn, 0x03, 0x83, 3, (VARSTORE, self.leds[0])):
            caps["led"] = "standard"
        caps["battery"] = self._try(self.t, self.txn, 0x07, 0x80, 2) is not None
        return caps

    def report(self):
        """What the device answers to read-only questions, for working out support."""
        self.connect()
        replies = {}
        for led in LED_NAMES:
            for proto, cls, cid in (("extended", 0x0F, 0x84), ("standard", 0x03, 0x83)):
                try:
                    self.cmd(cls, cid, 3, (VARSTORE, led))
                    replies[str(led)] = proto
                    break
                except IOError:
                    if not self.t:
                        raise
        return {"vendor": "razer", "name": self.name, "product_id": f"{self.pid:04x}", "kind": self.kind,
                "in_device_list": self.pid in known_devices(), "profile_leds": self.leds,
                "led_replies": replies, "battery": self.caps["battery"]}

    def cmd(self, cls, cid, size, args=()):
        self.connect()
        pkt = packet(self.txn, cls, cid, size, args)
        try:
            for _ in range(4):
                r = self.t.xfer(pkt)
                if r[6] != cls or r[7] != cid:  # late answer to an earlier command (live streaming)
                    time.sleep(0.01)
                    continue
                if r[0] == OK:
                    return r
                if r[0] == UNSUPPORTED:
                    raise IOError("command not supported by this device")
                if r[0] == FAIL:
                    raise IOError("device rejected the command")
                time.sleep(0.05)
        except IOError:
            raise
        except Exception:
            self.close()
            raise IOError("device disconnected")
        raise IOError("device asleep - press a key to wake it")

    def close(self):
        if self.t:
            self.t.close()
        self.t = None

    # ---- live streaming (frames are not saved on the keyboard) ----
    def can_stream(self):
        return bool(self.kind == "keyboard" and self.t and self.caps and self.caps["led"] == "extended")

    def stream_row(self, colors, rows, arm=False):
        """Show one row of colours on every row of the keyboard."""
        data = [c for rgb in colors for c in rgb]
        try:
            for r in range(rows):
                self.t.send(packet(self.txn, 0x0F, 0x03, 0x47, (0, 0, r, 0, len(colors) - 1, *data)))
                time.sleep(0.002)
            if arm:  # switch from the built-in effect to the streamed frame
                self.t.send(packet(self.txn, 0x0F, 0x02, 6, (0, 0, 0x08)))
        except Exception:
            self.close()
            raise IOError("device disconnected")

    # ---- features ----
    def info(self):
        self.connect()
        return {"id": self.id, "vendor": "razer", "name": self.name, "kind": self.kind,
                "battery_supported": self.caps["battery"], "lighting": bool(self.caps["led"]),
                "effects": ["static", "breathe", "spectrum", "wave", "off"] if self.caps["led"] else [],
                "zones": [{"index": i, "name": LED_NAMES[x]} for i, x in enumerate(self.leds)] if self.caps["led"] == "extended" else [],
                "wave_speed": self.caps["led"] == "extended", "buttons": False}

    def status(self):
        out = {}
        if self.caps and self.caps["battery"]:
            out["battery"] = round(self.cmd(0x07, 0x80, 2)[9] * 100 / 255)
            out["charging"] = bool(self.cmd(0x07, 0x84, 2)[9])
        else:
            self.connect()
        if self.caps["led"] == "extended":
            out["brightness"] = round(self.cmd(0x0F, 0x84, 3, (VARSTORE, self.leds[0]))[10] * 100 / 255)
        elif self.caps["led"] == "standard":
            out["brightness"] = round(self.cmd(0x03, 0x83, 3, (VARSTORE, self.leds[0]))[10] * 100 / 255)
        return out

    def set_lighting(self, effect, rgb=(255, 255, 255), brightness=None, speed=5, direction=1, zone="all", **_):
        """speed 1 (slow) .. 10 (fast); direction 1 or 2."""
        self.connect()
        r, g, b = rgb
        ext = self.caps["led"] == "extended"
        if not self.caps["led"]:
            raise IOError("this device has no lighting control")
        val = None if brightness is None else round(max(0, min(100, int(brightness))) * 255 / 100)
        direction = 2 if int(direction) == 2 else 1
        if ext:
            for led in self.leds if zone in ("all", None) else [self.leds[int(zone)]]:
                base = (VARSTORE, led)
                if val is not None:
                    self.cmd(0x0F, 0x04, 3, (*base, val))
                if effect == "static":
                    self.cmd(0x0F, 0x02, 9, (*base, 0x01, 0, 0, 1, r, g, b))
                elif effect == "breathe":
                    self.cmd(0x0F, 0x02, 9, (*base, 0x02, 1, 0, 1, r, g, b))
                elif effect == "spectrum":
                    self.cmd(0x0F, 0x02, 6, (*base, 0x03))
                elif effect == "wave":
                    s = max(1, min(10, int(speed)))
                    speed_byte = round(0x70 - (s - 1) * (0x70 - 0x08) / 9)  # firmware: lower = faster
                    self.cmd(0x0F, 0x02, 6, (*base, 0x04, direction, speed_byte))
                elif effect == "off":
                    self.cmd(0x0F, 0x02, 6, (*base, 0x00))
        else:
            if val is not None:
                self.cmd(0x03, 0x03, 3, (VARSTORE, self.leds[0], val))
            if effect == "static":
                self.cmd(0x03, 0x0A, 4, (0x06, r, g, b))
            elif effect == "breathe":
                self.cmd(0x03, 0x0A, 8, (0x03, 0x01, r, g, b))
            elif effect == "spectrum":
                self.cmd(0x03, 0x0A, 1, (0x04,))
            elif effect == "wave":
                self.cmd(0x03, 0x0A, 2, (0x01, direction))
            elif effect == "off":
                self.cmd(0x03, 0x0A, 1, (0x00,))


def discover(cache, profiles=None):
    """One RazerDevice per connected Razer product id."""
    by_pid = {}
    for e in hid.enumerate(VID):
        by_pid.setdefault(e["product_id"], []).append(e)
    return [RazerDevice(pid, (es[0]["product_string"] or f"Razer {pid:04x}").strip(), es, cache,
                        (profiles or {}).get(f"razer-{pid:04x}"))
            for pid, es in by_pid.items()]
