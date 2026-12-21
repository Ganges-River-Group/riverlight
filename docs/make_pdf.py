#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
"""Writes docs/riverlight.html. Print that page from Chrome, without headers, to get the PDF."""
import html, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(HERE))
from peripherals import sync  # noqa: E402

old = open(os.path.join(HERE, "riverlight.html"), encoding="utf-8").read()
LOGO = re.search(r"<svg.*?</svg>", old, re.S)[0]  # the brand lockup, carried over from the last build

DEVICES = json.load(open(os.path.join(HERE, "../web/devices.json"), encoding="utf-8"))
WORKS = [d for d in DEVICES if any(d[k] not in ("none", "unknown") for k in ("battery", "lighting", "buttons"))]
LIT = [d for d in DEVICES if d["lighting"] not in ("none", "unknown")]


def wave():
    """Six moments of the linked wave, computed by the function that drives the real lights."""
    cols, out = 18, []
    xs = [(c, 40 * c) for c in range(cols)] + [(c, 40 * cols + 60 + 52 * i) for i, c in enumerate(sync.mouse_columns(cols, "right", 2))]
    for row in range(6):
        for c, x in xs:
            r, g, b = sync.color(c, row * .25, cols, 5, 1)
            out.append(f'<rect x="{x}" y="{row * 58}" width="{36 if c < cols else 46}" height="46" fill="rgb({r},{g},{b})"/>')
    return f'<svg viewBox="0 0 880 336">{"".join(out)}</svg>'


TITLE = ('<svg class="name" viewBox="0 0 1000 235"><defs><linearGradient id="g">' + "".join(
    f'<stop offset="{i / 8}" stop-color="{c}"/>' for i, c in enumerate("#f55 #fb3 #ef3 #3f6 #3ef #59f #b6f #f4b #f55".split()))
    + '</linearGradient></defs><text x="0" y="170" font-family="Yatra" font-size="200" fill="url(#g)">Riverlight</text></svg>')

CSS = """
@font-face{font-family:Yatra;src:url(../web/fonts/YatraOne-Regular.woff2)}
@font-face{font-family:Hind;src:url(../web/fonts/Hind-400.woff2);font-weight:400}
@font-face{font-family:Hind;src:url(../web/fonts/Hind-600.woff2);font-weight:600}
@page{size:11in 8.5in;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
body{font:400 12pt/1.55 Hind;color:#1C1A17;-webkit-print-color-adjust:exact}
section{width:11in;height:8.5in;padding:.6in .75in;position:relative;overflow:hidden;break-after:page;background:#F7F1E6}
section:last-child{break-after:auto}
h1{font:400 118pt/.92 Yatra;color:#fff}
h2{font:400 31pt/1.12 Yatra;color:#13233F;text-wrap:balance}
p{text-wrap:pretty}p+p{margin-top:11pt}
img{display:block;border:1px solid #E9DFCE}
.cover{background:#13233F}.cover svg{width:2.5in;height:auto;display:block}.cover h1{position:absolute;left:.7in;bottom:.6in}
.cover .name{position:absolute;left:.68in;bottom:.35in;width:9.6in}
.wave svg{width:9.5in;height:auto;display:block;margin:.3in 0 .12in}.wave .l{display:flex;font-size:11pt;color:#6B6257}.wave .l b{font-weight:400;width:8.42in}.wave p.w{max-width:8in;margin-top:.25in}
.open{display:grid;grid-template-columns:3.6in 1fr;column-gap:.6in}.open div{font-size:15pt;line-height:1.5}
.open small{position:absolute;left:4.95in;right:.75in;bottom:.6in;font-size:10pt;color:#6B6257;line-height:1.5}
.plate{padding:.5in .75in 0}.plate h2{height:.66in}.plate img{width:9.5in;height:6.218in}.plate p{margin-top:.13in;font-size:11.5pt;max-width:8.6in;line-height:1.4}
.tall{padding:.6in .75in}.tall h2{width:4.8in;font-size:44pt;line-height:1.06}.tall p{position:absolute;left:.75in;bottom:.6in;width:4.4in}.tall img{position:absolute;right:.9in;top:.5in;height:7.5in;width:auto}
.end h2{color:#fff;font-size:54pt;line-height:1.05;max-width:8.6in}.end p{position:absolute;left:.75in;bottom:1.35in;color:#fff;font-size:15pt}.end small{position:absolute;left:.75in;right:2.4in;bottom:.6in;font-size:9.5pt;line-height:1.45;color:rgba(247,241,230,.7)}
table{width:100%;border-collapse:collapse;margin-top:.3in}td{border-top:1px solid #6B6257;padding:8pt 18pt 9pt 0;vertical-align:top}td:first-child{width:3.5in;font-weight:600;color:#13233F}
.after{margin-top:.28in;max-width:8.2in}
.bands{padding:0;display:grid;grid-template-columns:6.1in 1fr}.bands ul{list-style:none;display:flex;flex-direction:column;height:8.5in}
.bands li{display:flex;justify-content:space-between;align-items:flex-end;padding:0 .3in 7pt .75in;font-size:11pt;line-height:1.3}.bands li b{font:400 17pt/1 Yatra}.bands li span{text-align:right}
.type{padding:.6in .7in .6in .5in;background:#fff}.type .y{font:400 60pt/1 Yatra;color:#13233F}.type .h{font-size:34pt;line-height:1.1;margin-top:.5in;color:#13233F}.type p{margin-top:9pt}
"""


def plate(name, title, note):
    return f'<section class="plate"><h2>{title}</h2><img src="plates/{name}.webp" alt="{html.escape(title, True)}"><p>{note}</p></section>'


def band(name, value, job, grow, ink):
    return f'<li style="background:{value};color:{ink};flex:{grow}"><b>{name}</b><span>{job}<br>{value}</span></li>'


PAGES = [
    f'<section class="cover">{LOGO}{TITLE}</section>',
    '''<section class="open"><h2>One small app for your keyboard and mouse</h2><div>
<p>Riverlight shows the battery, sets the lights and programs the buttons on Razer and Logitech devices. It does this without Synapse or G HUB.</p>
<p>It runs on your own computer and opens in a browser window. There is no account to make.</p>
<p>When a battery runs low the lights pulse red. You choose the level, and whether every device pulses or only the one that needs charging.</p>
<p>If you would rather it looked different, type what you want and it changes.</p></div>
<small>The pictures in this document are the real window with a Logitech G502 LIGHTSPEED and a Razer BlackWidow V4 Tenkeyless HyperSpeed connected.</small></section>''',
    plate("original", "Everything is on one page", "Each device has a card with its battery and its lights. Settings that apply to both sit above them."),
    f'''<section class="wave"><h2>One wave across both devices</h2>{wave()}<div class="l"><b>Keyboard, left to right</b><span>Mouse</span></div>
<p class="w">Each row is a quarter of a second after the one above. The colours come from the code that drives the lights. The wave crosses the keyboard, then reaches the mouse&rsquo;s DPI bars and its logo.</p>
<p class="w">Riverlight draws it live, 25 times a second, so it uses more battery than a built in effect and needs the app running. It needs a Razer keyboard and a Logitech mouse that both accept live colour.</p></section>''',
    plate("buttons", "The buttons are saved in the mouse", "A button can be a key with modifiers, a media key, a DPI change or nothing. It works on any computer afterwards. The first change saves a backup you can restore."),
    f'''<section><h2>Which devices work</h2><table>
<tr><td>Tested with Riverlight</td><td>Razer BlackWidow V4 Tenkeyless HyperSpeed and Logitech G502 LIGHTSPEED, on a Mac.</td></tr>
<tr><td>Expected to work</td><td>{len(WORKS) - 2} more models should have at least one feature. {len(LIT)} models in all should have lighting, some only if that version has coloured lights.</td></tr>
<tr><td>Listed as unsupported or unknown</td><td>{len(DEVICES) - len(WORKS)} models, including most older ones and Razer Blade laptops.</td></tr>
<tr><td>Button programming</td><td>Logitech G mice that store their settings in the newer format.</td></tr>
<tr><td>Computers</td><td>There are installers for macOS, Windows and Linux. Only the Mac version has been used with real devices.</td></tr></table>
<p class="after">The list is built from the device tables of openrazer, libratbag and Solaar, three open source projects that worked out how these devices talk. You can search it at the bottom of the window.</p></section>''',
    '''<section class="open"><h2>If you want it different, say so</h2><div>
<p>Press Change this app, type a sentence, and a language model restyles the window. You see it before you keep it, and you can go back.</p>
<p>We call this a Delta Interface. &Delta; is the mathematical sign for change, and the Ganges ends in the largest delta in the world, where one river reaches the sea by many channels.</p>
<p>It needs your own Anthropic API key, and Anthropic bills you for each request. Everything else in Riverlight works without one.</p></div>
<small>The next four pages show the same window. Claude, the language model behind the feature, wrote the example designs for this document.</small></section>''',
    plate("battery", "&ldquo;I only open this to check the battery.&rdquo;", "The readings are large enough to see from across a desk, and the settings have moved below them."),
    plate("night", "&ldquo;Black and white, and much bigger.&rdquo;", "For tired eyes, or poor sight. The text is about a third larger. The logo keeps its own colours."),
    '<section class="tall"><h2>&ldquo;Make it thin enough to sit beside another window.&rdquo;</h2><p>The same app at the width of a phone, with the devices first. Only the row of preset colours was dropped.</p><img src="plates/strip.webp" alt="Riverlight as a narrow strip"></section>',
    plate("refused", "&ldquo;Hide everything except the colours.&rdquo;", "Refused. This would have hidden the battery reading and its warning. The app left the window as it was and said why."),
    '''<section><h2>What leaves the computer</h2><table>
<tr><td>Sent to Anthropic when you ask for a change</td><td>The sentence you typed, the code that draws the page, and the design you are using now.</td></tr>
<tr><td>Not sent with it</td><td>The readings on the screen, and the names of the devices connected.</td></tr>
<tr><td>When you do not ask</td><td>Nothing is sent.</td></tr>
<tr><td>The key</td><td>Stored on your computer in a file that only your account can read. The app shows its last four characters and never the whole key.</td></tr>
<tr><td>What comes back</td><td>Styling and headings. The app does not run code from the model, and a design cannot load anything from another website.</td></tr></table>
<p class="after">Battery, lighting and buttons never use the internet. If you ask for help with a device, Riverlight also sends the name and features of that device. The language model requires Anthropic to retain requests for 30 days.</p></section>''',
    '<section class="bands"><ul>' + "".join([
        band("Sand", "#F7F1E6", "The page", 5, "#1C1A17"), band("White", "#FFFFFF", "Cards", 3, "#1C1A17"),
        band("Night", "#13233F", "Header, headings", 3, "#FFFFFF"), band("Ink", "#1C1A17", "Text", 1.5, "#FFFFFF"),
        band("Ember", "#A64B00", "Buttons, links", 1.5, "#FFFFFF"), band("River", "#2E4A72", "Battery bars", 1.2, "#FFFFFF"),
        band("Silt", "#E9DFCE", "Rules, empty bars", 1.2, "#1C1A17"), band("Stone", "#6B6257", "Secondary text", 1.2, "#FFFFFF"),
        band("Saffron", "#FF9933", "Accent on Night", 1.2, "#13233F"), band("Saffron wash", "#FFE7C7", "Messages", 1.2, "#1C1A17"),
    ]) + '''</ul><div class="type"><h2>Colours and type</h2><p>The colours are Ganges River Group&rsquo;s, shown roughly in the amounts Riverlight uses them.</p>
<div class="y" style="margin-top:.45in">Yatra One</div><p>Names and headings.</p>
<div class="h">Hind</div><p>Everything else.</p>
<p style="margin-top:.4in">The rainbow in the name is the linked wave. It keeps the speed and direction you choose for the lights.</p></div></section>''',
    '''<section class="cover end"><h2>Riverlight is free, and the source is open.</h2><p>github.com/Ganges-River-Group/riverlight<br>agent@gangesrivergroup.com<br>gangesrivergroup.com</p><small>Made by Ganges River Group, a DBA of Kokka &amp; Company, and released under the GNU General Public License, version 3 or later. It comes with no warranty. It has no connection with Razer or Logitech, whose names are their own trademarks.</small></section>''',
]
with open(os.path.join(HERE, "riverlight.html"), "w", encoding="utf-8") as f:
    f.write('<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><title>Riverlight, Ganges River Group</title>'
            f'<style>{CSS}</style></head><body>{"".join(PAGES)}</body></html>')
