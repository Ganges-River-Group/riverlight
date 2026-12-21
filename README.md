# Peripherals

Battery, lighting and button programming for Razer and Logitech keyboards and mice, without
Synapse or G HUB. It's a small local web app (`app.py`): the window only talks to `127.0.0.1:8765`
on this computer. Styled with the Ganges River Group palette and type.

![The Peripherals window](docs/screenshot.png)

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
- **Razer:** any keyboard that uses the openrazer protocol. The right USB interface and transaction
  ID are found by probing on first connect, then remembered, so models need no table.
- **Logitech:** any HID++ 2.0 device on a LIGHTSPEED, Unifying or Bolt receiver, over USB, or over
  Bluetooth. Features are discovered from the device itself.

## Install
| | |
|---|---|
| **macOS** | `bash platform/macos/install.sh`, then double-click **Peripherals.app**. No permissions are needed. |
| **Windows** | Double-click `platform\windows\Install Peripherals.bat`. If it says Python is missing, run `winget install -e --id Python.Python.3.13` first. This creates Start-menu and desktop shortcuts. |
| **Linux** | `bash platform/linux/install.sh`. This installs a udev rule (sudo, once) and an app-menu entry. Replug the receiver afterwards. |

`bash platform/make_release.sh` builds one zip per OS in `dist/` to copy onto another computer.

Settings, lighting and backups are stored in:
- macOS: `~/Library/Application Support/Peripherals`
- Windows: `%APPDATA%\Peripherals`
- Linux: `~/.config/peripherals`

## Notes
- Close Synapse, G HUB, Solaar or OpenRGB while using this, so they don't fight over the device.
- Protocol sources: [openrazer](https://github.com/openrazer/openrazer),
  [Solaar](https://github.com/pwr-Solaar/Solaar), [libratbag](https://github.com/libratbag/libratbag).
- Tested on macOS with a Razer BlackWidow V4 Tenkeyless HyperSpeed and a Logitech G502 LIGHTSPEED.
  The Windows and Linux versions haven't been tested on real hardware yet.
- Not affiliated with or endorsed by Razer or Logitech. Product names are their owners' trademarks.
- The Ganges River Group name and logo belong to Ganges River Group.
