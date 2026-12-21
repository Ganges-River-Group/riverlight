# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
"""Delta Interface: the person using the app reshapes its front end by describing the change.

A language model answers with data only: a stylesheet and replacement headings, or the LED ids of a
Razer device. It never supplies code that runs, and nothing is saved until the person keeps it.
See docs/delta-interface.pdf for the principles.
"""
import json, os, re, threading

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


def ask(key, system, user, schema):
    """One request; returns (answer, tokens used)."""
    if not key:
        raise ValueError("add an API key first")
    try:
        import anthropic
    except ImportError:
        raise ValueError("the Anthropic package is missing - run the Riverlight installer again") from None
    if not BUSY.acquire(blocking=False):
        raise ValueError("still working on the last request")
    try:
        client = anthropic.Anthropic(api_key=key, timeout=300.0, max_retries=1)
        with client.beta.messages.stream(
                model=MODEL, max_tokens=32000,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default") as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise ValueError("the API key was not accepted") from None
    except anthropic.PermissionDeniedError:
        raise ValueError(f"this API key isn't allowed to use {MODEL}") from None
    except anthropic.RateLimitError:
        raise ValueError("rate limit reached - try again in a minute") from None
    except anthropic.APIStatusError as e:
        raise ValueError(f"the API returned an error ({e.status_code}): {str(e.message)[:200]}") from None
    except anthropic.APIConnectionError:
        raise ValueError("couldn't reach the API - check the internet connection") from None
    finally:
        BUSY.release()
    if msg.stop_reason != "end_turn":
        raise ValueError({"max_tokens": "the answer was cut off - ask for a smaller change",
                          "refusal": "the model declined this request"}.get(msg.stop_reason, "no usable answer - try again"))
    try:
        out = json.loads("".join(b.text for b in msg.content if b.type == "text"))
    except ValueError:
        raise ValueError("no usable answer - try again") from None
    u = msg.usage
    return out, u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0) + u.output_tokens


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
