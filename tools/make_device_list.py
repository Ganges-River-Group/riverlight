#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
"""Rebuilds web/devices.json and docs/COMPATIBLE_DEVICES.md from the openrazer, libratbag and Solaar tables.

usage: make_device_list.py REF
REF holds openrazer's driver files as rk.c rk.h (keyboards) and rm.c rm.h (mice), a libratbag checkout
as lrb/, and Solaar's lib/logitech_receiver/descriptors.py as desc.py. They are parsed, never run.
"""
import ast, collections, glob, json, os, re, sys

REF = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LED = {"backlight": 5, "logo": 4, "scroll": 1, "left": 0x11, "right": 0x10}
read = lambda n: open(os.path.join(REF, n), encoding="utf-8").read()


def body(src, head):
    i = src.index("\n{", src.index(head))
    return src[i:src.index("\n}", i)]


def cases(text):
    """{device: code its case runs}, following fallthrough."""
    groups, names, code = [], [], []
    for line in text.splitlines():
        m = re.match(r"\s*case USB_DEVICE_ID_RAZER_(\w+):", line)
        if m or re.match(r"\s*default:", line):
            if code:
                groups.append((names, "\n".join(code)))
                names, code = [], []
            if not m:
                break
            names.append(m[1])
        elif names and line.strip():
            code.append(line)
    if names:
        groups.append((names, "\n".join(code)))
    out = {}
    for i, (ns, c) in enumerate(groups):
        j = i
        while "fallthrough" in groups[j][1] and j + 1 < len(groups):
            j += 1
            c += groups[j][1]
        out.update({n: c for n in ns})
    return out


def razer(cfile, hfile, kind):
    src, rows = read(cfile), []
    ids = re.findall(r"#define USB_DEVICE_ID_RAZER_(\w+)\s+(0x\w+)", read(hfile))
    names = {k: re.search(r'"(.+?)(?:\\n)?"', v) for k, v in cases(body(src, "razer_attr_read_device_type(")).items()}
    probe = cases(src[src.index("static int razer_kbd_probe" if kind == "keyboard" else "static int razer_mouse_probe"):])
    main = cases(body(src, "razer_attr_write_matrix_effect_static("))
    zoned = cases(body(src, "razer_attr_write_matrix_effect_static_common(")) if kind == "mouse" else {}
    for dev, pid in ids:
        name = (names[dev][1] if names.get(dev) else "Razer " + dev.replace("_", " ").title())
        attrs, m, z = probe.get(dev, ""), main.get(dev, ""), zoned.get(dev, "")
        r = {"brand": "Razer", "kind": kind, "name": name, "ids": [f"{int(pid, 16):04x}"],
             "battery": "expected" if "charge_level" in attrs else "none", "lighting": "none", "buttons": "none"}
        if kind == "keyboard":
            if re.search(r"Blade|Book", name):
                r.update(kind="laptop", lighting="unknown")
            elif "extended_matrix_effect_static(VARSTORE, BACKLIGHT" in m:
                r["lighting"] = "expected"
            elif "extended" in m:
                r["lighting"] = "unknown"
            elif "standard_matrix_effect_static" in m:
                r["lighting"] = "basic"
        else:
            leds = [v for k, v in LED.items() if f"dev_attr_{k}_matrix_effect_static" in attrs]
            if "razer_chroma_extended_matrix_effect_static(" in z and leds:
                r.update(lighting="expected", leds=leds)
            elif "ZERO_LED" in m:
                r.update(lighting="expected", leds=[0])
            elif "standard_matrix_effect_static" in z:
                r["lighting"] = "basic"
        rows.append(r)
    return rows


gaming = lambda name: bool(re.search(r"\bG\d{1,3}|\bG ?PRO\b", name, re.I))


def logitech():
    rows, by_id = [], {}

    def add(name, ids, kind, old, gaming):
        hit = next((by_id[i] for i in ids if i in by_id), None)
        if hit:
            hit["ids"] = sorted(set(hit["ids"]) | set(ids))
            hit["_old"] = hit["_old"] or old
        else:
            kind = "keyboard" if "Keyboard" in name else "touchpad" if re.search("Touchpad|T650", name) else kind
            hit = {"brand": "Logitech", "kind": kind, "name": name, "ids": sorted(ids), "_old": old, "_g": gaming}
            rows.append(hit)
        by_id.update({i: hit for i in ids})

    for f in sorted(glob.glob(os.path.join(REF, "lrb/data/devices/logitech-*.device"))):
        t = open(f, encoding="utf-8").read()
        get = lambda k: (re.search(rf"^{k}=(.*)$", t, re.M) or [None, ""])[1]
        name = get("Name").replace("Logitech ", "")
        if get("DeviceType") == "other" or "Headset" in name:
            continue
        add(name, [i.split(":")[-1].lower() for i in get("DeviceMatch").split(";") if i],
            get("DeviceType") or "mouse", get("Driver") != "hidpp20", gaming(name))
    kind = "keyboard"
    src = read("desc.py")
    marks = [(m.start(), m[1].lower()) for m in re.finditer(r"^# (Keyboards|Mice|Trackballs|Touchpads?|Headset)\b", src, re.M)]
    lines = [src.count("\n", 0, p) + 1 for p, _ in marks]
    for n in ast.walk(ast.parse(src)):
        if not (isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_D"):
            continue
        sec = [k for (_, k), ln in zip(marks, lines) if ln < n.lineno][-1:]
        kind = {"keyboards": "keyboard", "mice": "mouse", "trackballs": "trackball"}.get(sec[0] if sec else "", None)
        if not kind:
            continue
        kw = {k.arg: ast.literal_eval(k.value) for k in n.keywords if k.arg in ("protocol", "wpid", "usbid", "btid", "codename")}
        ids = kw.get("wpid") or ()
        ids = [x.lower() for x in ([ids] if isinstance(ids, str) else ids)]
        ids += [f"{kw[k]:04x}" for k in ("usbid", "btid") if kw.get(k)]
        name = (ast.literal_eval(n.args[0]) if n.args else None) or kw.get("codename")
        if not name:
            continue
        add(name, ids, kind, (kw.get("protocol") or 2.0) < 2.0, gaming(name))
    for r in rows:
        old, g = r.pop("_old"), r.pop("_g")
        r["battery"] = "none" if old else "wireless"
        r["lighting"] = "none" if old or not g else "rgb"
        r["buttons"] = "expected" if g and not old and r["kind"] == "mouse" else "none"
    return rows


rows = razer("rk.c", "rk.h", "keyboard") + razer("rm.c", "rm.h", "mouse") + logitech()
merged = collections.OrderedDict()
for r in rows:  # the same model by cable and by receiver has two product ids
    r["name"] = re.sub(r"\s*\((Wired|Wireless|Receiver|Bluetooth)\)|(?<=\w) (Wired|Receiver)$", "", r["name"]).replace("Razer ", "", 1).strip()
    k = (r["brand"], r["kind"], r["name"].lower())
    if k in merged:
        m = merged[k]
        m["ids"] = sorted(set(m["ids"] + r["ids"]))
        for f in ("battery", "lighting", "buttons"):
            if m[f] == "none":
                m[f] = r[f]
        if "leds" in r:
            m.setdefault("leds", r["leds"])
    else:
        merged[k] = r
rows = sorted(merged.values(), key=lambda r: (r["brand"], r["kind"], r["name"].lower()))
TESTED = {("Razer", "02d5"): ("battery", "lighting"), ("Logitech", "407f"): ("battery", "lighting", "buttons")}
for r in rows:
    for (brand, pid), fields in TESTED.items():
        if r["brand"] == brand and pid in r["ids"]:
            r["tested"] = True
            r["name"] = r["name"].replace("G502 Hero Wireless", "G502 LIGHTSPEED")
            r.update({f: "tested" for f in fields})
if sum(bool(r.get("tested")) for r in rows) != len(TESTED):
    sys.exit("a tested device is missing from the tables")
with open(os.path.join(ROOT, "web/devices.json"), "w") as f:
    f.write("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n]\n")
SAY = {"tested": "**tested**", "expected": "expected", "basic": "basic effects", "rgb": "if it has RGB",
       "wireless": "if wireless", "unknown": "unknown", "none": "–"}
with open(os.path.join(ROOT, "docs/COMPATIBLE_DEVICES.md"), "w") as f:
    f.write("# Compatible devices\n\nGenerated by `tools/make_device_list.py` from the openrazer, libratbag and Solaar device tables.\n"
            "**Tested** means it was used with Riverlight on real hardware. **Expected** means the code sends the commands\n"
            "those projects use for that model, but nobody has tried it here. A dash means Riverlight can't do it.\n")
    for brand in ("Razer", "Logitech"):
        for kind in ("keyboard", "mouse", "trackball", "touchpad", "laptop"):
            sel = [r for r in rows if r["brand"] == brand and r["kind"] == kind]
            if sel:
                f.write(f"\n## {brand}: {kind} ({len(sel)})\n\n| Device | Battery | Lighting | Buttons |\n|---|---|---|---|\n")
                f.writelines(f"| {r['name']} | {SAY[r['battery']]} | {SAY[r['lighting']]} | {SAY[r['buttons']]} |\n" for r in sel)
print(len(rows), collections.Counter((r["brand"], r["kind"], r["lighting"]) for r in rows))
