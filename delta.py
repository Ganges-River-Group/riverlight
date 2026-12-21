# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
"""Delta Interface: the person using the app reshapes its front end by describing the change.

A language model answers with data only: a stylesheet and replacement headings, or the LED ids of a
Razer device. It never supplies code that runs, and nothing is saved until the person keeps it.
See docs/DELTA_INTERFACE.md for how it is built.
"""
import http.client, json, os, re, ssl, threading, time
import urllib.error, urllib.request

MODEL = "claude-opus-5-6"
TEXT_IDS = ("name", "settings", "wave", "devices")
MAX_CSS, MAX_PROMPT, MAX_HISTORY = 60000, 4000, 20
BUSY = threading.Lock()


def _obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


STR = {"type": "string"}
DESIGN = _obj(
    summary={**STR, "description": "One or two plain sentences telling the person what changed, or why it can't be done"},
    css={**STR, "description": "The complete stylesheet, added after the page's own"},
    texts={"type": "array", "items": _obj(id={"type": "string", "enum": list(TEXT_IDS)}, text=STR)})
COMPAT = _obj(
    explanation={**STR, "description": "What the report shows and what to do next, in plain words, under 120 words"},
    has_profile={"type": "boolean"},
    kind={"type": "string", "enum": ["keyboard", "mouse", "other"]},
    leds={"type": "array", "items": {"type": "integer"}})

DESIGN_SYSTEM = """You restyle Riverlight, a small local app that shows and controls keyboards and mice.
The person describes a change; you return one stylesheet that is added after the page's own CSS, plus optional replacement headings. The page source is below.

How it works
- Return the complete stylesheet every time. It replaces the current custom stylesheet you are shown, so carry over what the person did not ask to change.
- CSS only. You can recolour, resize, re-space, reorder (`main` is a column flexbox, so `order` works), change grid columns, turn cards into rows, change type, add transitions.
- `texts` replaces headings by id: name (the app's name), settings, wave, devices. Return every replacement that should be in force; an empty list means the original wording.
- No network: remote images, fonts and @import are blocked. Installed fonts, gradients and data: images work.
- The page has light and dark variants through custom properties on :root. Keep both readable unless asked for one.

What holds
- The warnings, battery readings, Apply buttons, the low-battery setting, Rescan and Quit stay visible, legible (4.5:1 for text) and clickable. The app checks this and rejects a design that hides them.
- The Ganges River Group logo keeps its shape and colours; it may move or change size.
- Nothing may cover the Change button in the bottom right corner.
- Respect prefers-reduced-motion if you add movement.

If the request needs something CSS and headings can't do (new data, new behaviour), do the part you can and say plainly in `summary` what you left out."""

COMPAT_SYSTEM = """You help Riverlight support more Razer and Logitech devices. You get a read-only report from one connected device and the person's description of what is wrong.

Razer: the report lists which lighting LED ids answered a brightness query with the extended (class 0x0F) or standard (class 0x03) protocol. Ids: 0 whole device, 1 scroll wheel, 4 logo, 5 backlight, 16 right side, 17 left side. The app sends lighting only to the ids in the device's profile ("profile_leds"; 5 when there is none). If the extended protocol answered on ids the profile misses, or the kind is wrong, set has_profile true with the right kind and ids. Use only ids that answered with the extended protocol. An id can answer without a light being there, so if several answered, prefer the ones that fit the product and tell the person to try it and look.
Logitech: the app discovers features itself (0x8070/0x8071 lighting, 0x8100 onboard buttons, 0x1000/0x1001/0x1004 battery, 0x8080/0x8081 per-key lighting, not supported yet). There is no profile to change, so has_profile is false; explain what the feature list means for the request.

When has_profile is false, return kind "other" and an empty leds list. Say when the report doesn't settle the question. Never claim that something works: only the person can see the lights."""


class Store:
    """Key and designs, in the app's settings folder. The key is never sent to the page or logged."""

    def __init__(self, folder):
        self.key_file = os.path.join(folder, "llm-key")
        self.file = os.path.join(folder, "delta.json")
        try:
            with open(self.file) as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("current", None)
        self.data.setdefault("history", [])

    def key(self):
        try:
            with open(self.key_file) as f:
                return f.read().strip()
        except OSError:
            return ""

    def set_key(self, key):
        key = (key or "").strip()
        if not key:
            if os.path.exists(self.key_file):
                os.remove(self.key_file)
            return
        if not re.fullmatch(r"[\x21-\x7e]{20,400}", key):
            raise ValueError("that doesn't look like an API key")
        tmp = self.key_file + ".tmp"
        if os.path.exists(tmp):
            os.remove(tmp)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(key)
        os.replace(tmp, self.key_file)

    def save(self):
        tmp = self.file + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=1)
        os.replace(tmp, self.file)

    def public(self):
        k = self.key()
        return {"has_key": bool(k), "key_tail": k[-4:], "model": MODEL, "design": self.data["current"],
                "undo": len(self.data["history"])}

    def _change(self, design):
        self.data["history"] = (self.data["history"] + [self.data["current"]])[-MAX_HISTORY:]
        self.data["current"] = design
        self.save()

    def keep(self, design):
        self._change(clean_design(design))

    def reset(self):
        if self.data["current"] is not None:
            self._change(None)

    def undo(self):
        if self.data["history"]:
            self.data["current"] = self.data["history"].pop()
            self.save()


def clean_design(d):
    css = str(d.get("css") or "")
    if len(css) > MAX_CSS:
        raise ValueError("that design is too large")
    texts = {t["id"]: str(t["text"])[:60] for t in d.get("texts") or [] if t.get("id") in TEXT_IDS and str(t.get("text", "")).strip()}
    return {"summary": str(d.get("summary") or "")[:600], "css": css,
            "texts": [{"id": k, "text": v} for k, v in texts.items()]}


def check_prompt(p):
    p = (p or "").strip()
    if not p:
        raise ValueError("type what you want first")
    if len(p) > MAX_PROMPT:
        raise ValueError(f"keep it under {MAX_PROMPT} characters")
    return p


def _tls():
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats()["x509_ca"] and os.path.exists("/etc/ssl/cert.pem"):
        ctx.load_verify_locations("/etc/ssl/cert.pem")  # python.org's macOS build ships without certificates
    return ctx


def _open(req):
    """Send the request, trying once more if the API is busy or the connection drops."""
    for last in (False, True):
        try:
            return urllib.request.urlopen(req, timeout=300, context=_tls())
        except urllib.error.HTTPError as e:
            if last or not (e.code == 429 or e.code >= 500):
                raise
        except OSError:
            if last:
                raise
        time.sleep(2)


def _read(stream):
    """Collect a streamed answer: (text, stop reason, tokens used)."""
    text, stop, usage = [], None, {}
    for line in stream:
        if not line.startswith(b"data:"):
            continue
        ev = json.loads(line[5:])
        kind = ev.get("type")
        if kind == "message_start":
            usage.update(ev["message"].get("usage") or {})
        elif kind == "content_block_start" and ev["content_block"].get("type") == "text":
            text.append(ev["content_block"].get("text") or "")
        elif kind == "content_block_delta" and ev["delta"].get("type") == "text_delta":
            text.append(ev["delta"]["text"])
        elif kind == "message_delta":
            stop = ev["delta"].get("stop_reason") or stop
            usage.update({k: v for k, v in (ev.get("usage") or {}).items() if v is not None})
        elif kind == "error":
            raise ValueError("the API stopped with an error: " + str((ev.get("error") or {}).get("message"))[:200])
        elif kind == "message_stop":
            return "".join(text), stop, sum(usage.get(k) or 0 for k in (
                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"))
    raise ConnectionError("the answer ended early")


def ask(key, system, user, schema):
    """One request; returns (answer, tokens used). Plain HTTPS: Anthropic's package would add over 50 MB."""
    if not key:
        raise ValueError("add an API key first")
    if not BUSY.acquire(blocking=False):
        raise ValueError("still working on the last request")
    body = {"model": MODEL, "max_tokens": 32000, "stream": True, "fallbacks": "default",
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": schema}}}
    req = urllib.request.Request(
        os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages",
        json.dumps(body).encode(), {
            "Content-Type": "application/json", "Authorization": "Bearer " + key, "User-Agent": "riverlight",
            "anthropic-version": "2026-10-21", "anthropic-beta": "server-side-fallback-2026-07-01"})
    try:
        with _open(req) as r:
            text, stop, tokens = _read(r)
    except urllib.error.HTTPError as e:
        try:
            why = str(json.loads(e.read())["error"]["message"])[:200]
        except (ValueError, KeyError, TypeError, OSError):
            why = e.reason
        raise ValueError({401: "the API key was not accepted",
                          403: f"this API key isn't allowed to use {MODEL}",
                          429: "rate limit reached - try again in a minute"}.get(
                              e.code, f"the API returned an error ({e.code}): {why}")) from None
    except (OSError, http.client.HTTPException):
        raise ValueError("couldn't reach the API - check the internet connection") from None
    finally:
        BUSY.release()
    if stop != "end_turn":
        raise ValueError({"max_tokens": "the answer was cut off - ask for a smaller change",
                          "refusal": "the model declined this request"}.get(stop, "no usable answer - try again"))
    try:
        return json.loads(text), tokens
    except ValueError:
        raise ValueError("no usable answer - try again") from None


def design(key, prompt, base, page):
    prompt = check_prompt(prompt)
    base = clean_design(base or {})
    out, tokens = ask(key, DESIGN_SYSTEM + "\n\n<page_source>\n" + page + "\n</page_source>",
                      "<current_custom_design>\n" + json.dumps({"css": base["css"], "texts": base["texts"]}) +
                      "\n</current_custom_design>\n\nThe change I want: " + prompt, DESIGN)
    return clean_design(out), tokens


def clean_profile(p, report):
    """Only lighting ids that answered the read-only probe can go into a device profile."""
    answered = {int(i) for i, proto in (report.get("led_replies") or {}).items() if proto == "extended"}
    leds = sorted({int(i) for i in p.get("leds") or []})
    if p.get("kind") not in ("keyboard", "mouse", "other") or not leds or not set(leds) <= answered:
        return None
    return {"kind": p["kind"], "leds": leds}


def compat(key, prompt, report):
    out, tokens = ask(key, COMPAT_SYSTEM, "<device_report>\n" + json.dumps(report, indent=1) +
                      "\n</device_report>\n\nWhat I see: " + check_prompt(prompt), COMPAT)
    prof = clean_profile(out, report) if out.get("has_profile") and report.get("vendor") == "razer" else None
    return {"explanation": str(out.get("explanation", ""))[:2000], "profile": prof}, tokens
