# Delta Interface: notes for developers

[delta-interface.pdf](delta-interface.pdf) explains the idea to clients. This page is for people building it.

## The parts
- `web/delta.js`: the change panel, the preview and the on-screen check. The panel sits in a shadow root
  with inline `!important` styles, so a design can't restyle or remove it.
- `delta.py`: the request to the model, the instructions it gets, the key file and the design history.
- `app.py`: the `/api/delta/*` routes and the Content-Security-Policy header.

## What a design has to leave alone
`broken()` in `web/delta.js` measures these after every change and when the app opens.

| What | Test |
|---|---|
| Device cards, readings, battery bars, Apply, the low battery setting, Rescan, Quit, the logo | on the page, larger than 4 px both ways, visible |
| Apply, Rescan, Quit, the low battery setting | `pointer-events` is not `none` |
| The Change button | topmost at its own position, inside the window |
| The page | at least 90% opaque, no filter |

It does not measure contrast or overlapping text. The preview, the last 20 designs and `Shift+Esc` cover that.

## Adding it to another app
1. Finish the original design. It has to work with no key.
2. List what must not move, then write the check that measures it.
3. Name colours by role (`--page`, `--heading`, `--action`) and give sections stable ids.
4. Isolate the change panel from page styles.
5. Accept only styles and text from the model. Never run code it returns.
6. Block other origins with a Content-Security-Policy.
7. Keep the key readable only by its owner, and out of logs and API responses.
8. Test it with requests that hide a main button, cover the window, load a remote image, and use a bad key.

## The GRG starting look
Night `#13233F`, River `#2E4A72`, Saffron `#FF9933`, Ember `#A64B00`, Sand `#F7F1E6`, Silt `#E9DFCE`,
Stone `#6B6257`, Ink `#1C1A17`, Saffron wash `#FFE7C7`. Saffron is too pale for text on Sand or white.
Yatra One for names and headings from 20 px, one weight. Hind for everything else. Corners are 2 px.

## Rebuilding the PDF
`python3 docs/make_delta_pdf.py` writes `delta-interface.html`; print it from Chrome without headers.
The example stylesheets are in `plates/`.

## Related work
[Gradual generation of user interfaces](https://arxiv.org/abs/2601.17975) (Min et al.) and
[customising an email client by conversation](https://arxiv.org/abs/2605.11149) (Sreedhar, Kaul, Chilton).
