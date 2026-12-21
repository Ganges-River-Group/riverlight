#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kokka & Company
"""Writes docs/delta-interface.html. Print that page from Chrome, without headers, to get the PDF."""
import html, os, re
HERE = os.path.dirname(os.path.abspath(__file__))

old = open(os.path.join(HERE, "delta-interface.html"), encoding="utf-8").read()
LOGO = re.search(r"<svg.*?</svg>", old, re.S)[0]  # the brand lockup, carried over from the last build

CSS = """
@font-face{font-family:Yatra;src:url(../web/fonts/YatraOne-Regular.ttf)}
@font-face{font-family:Hind;src:url(../web/fonts/Hind-400.ttf);font-weight:400}
@font-face{font-family:Hind;src:url(../web/fonts/Hind-600.ttf);font-weight:600}
@page{size:11in 8.5in;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
body{font:400 12pt/1.55 Hind;color:#1C1A17;-webkit-print-color-adjust:exact}
section{width:11in;height:8.5in;padding:.6in .75in;position:relative;overflow:hidden;break-after:page;background:#F7F1E6}
section:last-child{break-after:auto}
h1{font:400 118pt/.92 Yatra;color:#fff}
h2{font:400 31pt/1.12 Yatra;color:#13233F;text-wrap:balance}
p{text-wrap:pretty}p+p{margin-top:11pt}
img{display:block;border:1px solid #E9DFCE}
.cover{background:#13233F}.cover svg{width:4.3in;height:auto;display:block}.cover h1{position:absolute;left:.7in;bottom:.6in}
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
    f'<section class="cover">{LOGO}<h1>Delta<br>Interface</h1></section>',
    '''<section class="open"><h2>Software your people can rearrange</h2><div>
<p>We design an app around the work. Then ten people use it, and each of them would have arranged it differently. One wants the text larger. One only ever needs a single number from it.</p>
<p>In an app with a Delta Interface, each of them presses a button, types what they would rather have, and sees it. They keep it or they go back. They do not need to raise a request with you or with us.</p>
<p>&Delta; is the mathematical sign for change, and the Ganges ends in the largest delta in the world, where one river reaches the sea by many channels.</p></div>
<small>The next five pages show Riverlight, our own app for keyboards and mice and the first we built this way. The window and its readings are real. Claude, the language model behind the feature, wrote the example designs for this document.</small></section>''',
    plate("original", "How it ships", "We design this version, and it works without a language model. Everyone starts here and can return to it at any time."),
    plate("battery", "&ldquo;I only open this to check the battery.&rdquo;", "The readings are large enough to see from across a desk, and the settings have moved below them."),
    plate("night", "&ldquo;Black and white, and much bigger.&rdquo;", "For tired eyes, or poor sight. The text is about a third larger. The logo keeps its own colours, and yours would too."),
    '<section class="tall"><h2>&ldquo;Make it thin enough to sit beside another window.&rdquo;</h2><p>The same app at the width of a phone, with the devices first. Only the row of preset colours was dropped.</p><img src="plates/strip.webp" alt="Riverlight as a narrow strip"></section>',
    plate("refused", "&ldquo;Hide everything except the colours.&rdquo;", "Refused. This would have hidden the battery reading and its warning. The app left the window as it was and said why."),
    '''<section><h2>What we settle with you first</h2><table>
<tr><td>What must never move</td><td>You tell us which warnings, figures and buttons the work depends on. The app checks for them on screen and refuses a design that hides one.</td></tr>
<tr><td>Who can change things</td><td>In Riverlight each person changes their own copy. A shared app may need one person in charge of the design.</td></tr>
<tr><td>Whose account pays</td><td>Every request is billed by the company that runs the language model. Riverlight uses the person&rsquo;s own key. Yours could use a company account.</td></tr>
<tr><td>Which model</td><td>Riverlight uses Claude, from Anthropic. If your organisation has already approved a provider, we start there.</td></tr>
<tr><td>What stays our job</td><td>People can change the look, the order and the headings. A new feature, a new report or a change to your data still comes to us.</td></tr></table>
<p class="after">The automatic check finds things that are missing. It cannot tell whether a design is easy to read, so every change is shown as a preview and earlier versions are kept.</p></section>''',
    '''<section><h2>What leaves the computer</h2><table>
<tr><td>Sent to Anthropic when someone asks for a change</td><td>The sentence they typed, the code that draws the page, and the design they are using now.</td></tr>
<tr><td>Not sent with it</td><td>The readings on the screen, and the names of the devices connected.</td></tr>
<tr><td>When nobody asks</td><td>Nothing is sent.</td></tr>
<tr><td>The key</td><td>Stored on the person&rsquo;s computer in a file that only their account can read. The app shows its last four characters and never the whole key.</td></tr>
<tr><td>What comes back</td><td>Styling and headings. The app does not run code from the model, and a design cannot load anything from another website.</td></tr></table>
<p class="after">This describes changes to the look of Riverlight. Its separate device help also sends the name and features of the device being asked about. The language model requires Anthropic to retain requests for 30 days, which matters if your organisation has a rule about that. We write the same page for your app before we build it.</p></section>''',
    '<section class="bands"><ul>' + "".join([
        band("Sand", "#F7F1E6", "The page", 5, "#1C1A17"), band("White", "#FFFFFF", "Cards", 3, "#1C1A17"),
        band("Night", "#13233F", "Header, headings", 3, "#FFFFFF"), band("Ink", "#1C1A17", "Text", 1.5, "#FFFFFF"),
        band("Ember", "#A64B00", "Buttons, links", 1.5, "#FFFFFF"), band("River", "#2E4A72", "Battery bars", 1.2, "#FFFFFF"),
        band("Silt", "#E9DFCE", "Rules, empty bars", 1.2, "#1C1A17"), band("Stone", "#6B6257", "Secondary text", 1.2, "#FFFFFF"),
        band("Saffron", "#FF9933", "Accent on Night", 1.2, "#13233F"), band("Saffron wash", "#FFE7C7", "Messages", 1.2, "#1C1A17"),
    ]) + '''</ul><div class="type"><h2>It starts in your brand</h2><p>Riverlight opens in ours: these colours, roughly in the amounts it uses them, and two typefaces. Your app would open in yours.</p>
<div class="y" style="margin-top:.45in">Yatra One</div><p>Names and headings.</p>
<div class="h">Hind</div><p>Everything else.</p>
<p style="margin-top:.4in">People can move away from it on their own screens. The original stays in the app, and new users always see that first.</p></div></section>''',
    '''<section class="cover end"><h2>Tell us what you are making, and when it has to exist.</h2><p>agent@gangesrivergroup.com<br>gangesrivergroup.com<br>1100 Liberty Avenue, Pittsburgh, PA</p><small>Ganges River Group is a DBA of Kokka &amp; Company. Riverlight is free software: github.com/Ganges-River-Group/riverlight. It has no connection with Razer or Logitech, whose names are their own trademarks.</small></section>''',
]
with open(os.path.join(HERE, "delta-interface.html"), "w", encoding="utf-8") as f:
    f.write('<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><title>Delta Interface, Ganges River Group</title>'
            f'<style>{CSS}</style></head><body>{"".join(PAGES)}</body></html>')
