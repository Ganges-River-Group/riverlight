# Riverlight

Battery, lighting and button programming for Razer and Logitech keyboards and mice, without
Synapse or G HUB. It's a small local web app (`app.py`): the window only talks to `127.0.0.1:8765`
on this computer. Styled with the Ganges River Group palette and type.

![The Riverlight window](docs/screenshot.png)

## What it does
- **Battery** for every connected device, with a **low-battery alert**: when a device reaches
  the threshold (default 10%), it pulses red. Choose whether every device pulses or only the low
  one. Lighting goes back to normal once you plug it in.
- **Lighting**
  - Razer keyboards: static, breathe, spectrum, wave (with speed and direction), off, and brightness.
  - Logitech keyboards and mice: static, breathe, cycle, off, per zone.
- **Keep lights on**: re-applies your lighting when a device wakes from sleep. On Logitech mice it
  also saves the lighting into the mouse, including the idle slots, so it doesn't dim when idle.
  It also sets the DPI indicator bars to always on. Turning this off returns them to automatic.
- **Linked wave**: one rainbow that runs across a Razer keyboard and carries on into a Logitech
  mouse. The app draws it live, so it needs to stay running, and it uses more battery than built-in
  effects. After 5 minutes without input (macOS), on quit, or when you apply another effect, the
  devices go back to their own saved effects.
- **Button programming** for Logitech G mice. Each button can be a mouse button, a keyboard key
  with modifiers, a media key, a DPI or profile function, or disabled. Mappings are saved in the
  mouse's own memory. The factory profile in ROM is never touched. The first change saves a backup
  (in the settings folder), and "Restore original backup" writes it back.

## Supported devices
Not every Razer and Logitech keyboard and mouse works. The app has been tested on two devices: a Razer
BlackWidow V4 Tenkeyless HyperSpeed and a Logitech G502 LIGHTSPEED. The rest of this table is what to
expect from comparing the code with the openrazer, libratbag and Solaar device lists.

| Devices | Battery | Lighting | Buttons |
|---|---|---|---|
| **Razer keyboards**, about 2018 and later (Huntsman, BlackWidow V3/V4, Ornata, Cynosa, DeathStalker V2) | yes, if wireless | expected | no |
| Razer Huntsman V3 Pro TKL / 8KHz | - | may not work (stores lighting differently) | no |
| Razer keyboards, 2014-2017 Chroma models | - | expected, basic effects | no |
| Razer Blade laptops | - | unknown | no |
| Razer keyboards before Chroma | - | no | no |
| **Razer mice** | expected, if wireless | no, on nearly all models | no |
| **Logitech G mice** with HID++ 2.0 (G502, G305, G703, G903, G Pro...) | yes, if wireless | expected, if the mouse has RGB | expected |
| Logitech G keyboards | yes, if wireless | whole-keyboard effects on some models, no per-key colours | no |
| Logitech MX and office devices | expected, on HID++ 2.0 models | no | no |
| Older Logitech devices (HID++ 1.0, such as the G500, G700, M510, K350), G300 and G600 | no | no | no |

**Linked wave** needs a Razer keyboard with the newer lighting protocol and a Logitech mouse that has
feature 0x8070. Button programming is refused on mice whose memory format the app doesn't recognise.

## Install
| | |
|---|---|
| **macOS** | `bash platform/macos/install.sh`, then double-click **Riverlight.app**. The devices need no permissions, but if this folder is inside Documents, Desktop or Downloads, macOS has to allow the app to read it. |
| **Windows** | Double-click `platform\windows\Install Riverlight.bat`. If it says Python is missing, run `winget install -e --id Python.Python.3.13` first. This creates Start-menu and desktop shortcuts. |
| **Linux** | `bash platform/linux/install.sh`. This installs a udev rule (sudo, once) and an app-menu entry. Replug the receiver afterwards. |

`bash platform/make_release.sh` builds one zip per OS in `dist/` to copy onto another computer.

Settings, lighting and backups are stored in:
- macOS: `~/Library/Application Support/Riverlight`
- Windows: `%APPDATA%\Riverlight`
- Linux: `~/.config/riverlight`

## Notes
- Close Synapse, G HUB, Solaar or OpenRGB while using this, so they don't fight over the device.
- Protocol sources: [openrazer](https://github.com/openrazer/openrazer),
  [Solaar](https://github.com/pwr-Solaar/Solaar), [libratbag](https://github.com/libratbag/libratbag).
- Only the macOS version has been tested on real hardware so far.
- Not affiliated with or endorsed by Razer or Logitech. Product names are their owners' trademarks.
- The Ganges River Group name and logo belong to Ganges River Group.

## License
Copyright (C) 2026 Kokka & Company

This program is free software: you can redistribute it and/or modify it under the terms of the GNU
General Public License as published by the Free Software Foundation, either version 3 of the License,
or (at your option) any later version. It comes with no warranty. See [LICENSE](LICENSE).

It builds on openrazer, Solaar, libratbag and hidpp. Their credits and licenses are in [NOTICE](NOTICE).
