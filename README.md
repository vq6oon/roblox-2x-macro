# Throw for Baddies - Roblox Boost Macro (Linux / Wayland)

Automated pixel-vision macro for **Throw for Baddies** on Roblox. It watches
the playfield for the amber circular boost button and clicks it the moment it
appears, so the 2x training boost is never missed.

Built for **Hyprland / Wayland** with the game running in **Sober** (Flatpak).
No memory reads, no injection, no game-file modification — screen pixels in,
mouse clicks out.

---

## What it targets

The boost button is a distinctive disc, measured from real captures at 1920x1080:

| Property | Value |
| :--- | :--- |
| Shape | perfect circle, aspect ratio 1.00 |
| Diameter | 128-132 px at 1080p |
| Fill colour | amber, dominant RGB(245, 199, 86) |
| Fill ratio over bbox | ~0.52 (ring with a hole, not a solid blob) |
| White glyph inside | ~0.16 of bbox area (the pointing-hand icon) |
| Spawn cadence | every ~11-13 seconds |

Gold coins and HUD pills share the amber hue but have fill ratios of
0.65-0.93 and essentially no white pixels, so the white-glyph test rejects
them. The button also **moves** between spawns, which is why the macro scans
the whole playfield instead of a fixed coordinate.

---

## Why this is a Linux port

The upstream project targeted Windows (`SendInput`, `mss`, `pynput`, `winsound`).
None of that exists here, and Wayland blocks the obvious replacements, so each
layer was re-measured on this machine:

| Layer | Windows original | This port | Why |
| :--- | :--- | :--- | :--- |
| Capture | `mss` | `grim` | Wayland has no X11 screen-read API |
| Input | `SendInput` | raw `uinput` absolute pointer | see below |
| Hotkeys | `pynput` | `/dev/input` reader | `pynput` is X11-only |
| Window state | `user32` | `hyprctl` | Hyprland compositor queries |

**The input problem.** `ydotool` looks like the obvious choice, but Hyprland's
pointer acceleration corrupts its absolute coordinates — a request for
`(400,300)` landed the cursor on `(801,601)`, roughly 2x. A private `uinput`
device with `ABS_X`/`ABS_Y` axes is mapped 1:1 by libinput, so it bypasses
acceleration entirely. Measured accuracy is a constant 1 px bias, compensated
by `ABS_OFFSET` in `wayland_input.py`. Verified across the screen:

```
req (100,100)   -> got (99,99)      err 1,1
req (960,540)   -> got (959,539)    err 1,1
req (1900,1060) -> got (1899,1059)  err 1,1
```

---

## Requirements

- Hyprland (other wlroots compositors would need the `hyprctl` calls replaced)
- `grim` for screen capture
- `python-evdev` for the input device
- Membership in the `input` group, and write access to `/dev/uinput`

```bash
sudo usermod -aG input "$USER"          # then log out and back in
sudo modprobe uinput
sudo chmod 660 /dev/uinput && sudo chgrp input /dev/uinput
```

---

## Quick start

```bash
./run_macro.sh --diagnose   # verify capture, input, and window detection
./run_macro.sh              # start the macro (off by default)
```

The launcher creates `.venv-linux` and installs dependencies on first run.
To set it up manually:

```bash
uv venv .venv-linux
uv pip install --python .venv-linux/bin/python -r requirements.txt
```

---

## Hotkeys

| Key | Action |
| :--- | :--- |
| `H` | Toggle macro ON / OFF |
| `F8` | Stop and exit |

Hotkeys are read directly from the keyboard device, so they work even while
the game has focus. `Backspace` is deliberately **not** the default quit key:
in Roblox it drops equipped items.

---

## CLI

| Flag | Purpose |
| :--- | :--- |
| `--diagnose` | Print capture / input / window / detection status and exit |
| `--dry-run` | Detect and report without ever clicking |
| `--once` | Stop after a single click |
| `--start-on` | Start with the macro already enabled |
| `--test-image PATH` | Run detection against a saved screenshot |
| `--expect-none` | Invert the `--test-image` exit code (negative fixture) |

---

## Configuration (`config.json`)

| Key | Default | Description |
| :--- | :--- | :--- |
| `mode` | `"full"` | `"full"` scans `playfield_box`; `"local_roi"` scans around the anchor |
| `playfield_box` | `0.02, 0.02, 0.98, 0.98` | Normalized region of the screen to scan |
| `search_radius_px` | `110` | Radius for `"local_roi"` mode |
| `click_jitter_radius_px` | `6` | Random offset from disc centre, clamped inside the disc |
| `click_interval_min_ms` | `120` | Minimum delay between clicks |
| `click_interval_max_ms` | `220` | Maximum delay between clicks |
| `click_hold_ms` | `28` | Left-button hold duration |
| `scan_interval_ms` | `40` | Delay between scans when nothing is found |
| `require_game_focus` | `true` | Pause unless the game window is focused |
| `target_window_class` | `org.vinegarhq.Sober` | Hyprland window class to look for |
| `hotkeys.toggle` / `hotkeys.quit` | `h` / `f8` | Hotkey names (see `KEYCODES` in `macro.py`) |

Detector thresholds live under `"detector"`. All area and size values are
normalized to 1080p and rescaled automatically, so the defaults work at 720p
and 1440p too.

---

## Behaviour

1. Waits for `H`.
2. Pauses automatically if the game window is not focused.
3. Captures the playfield, looks for the disc (~70 ms per crop on this
   machine, ~60 ms for the JPEG grab).
4. On detection: jitters the click point a few pixels inside the disc, clicks
   with a 28 ms hold, waits 120-220 ms, repeats.
5. When the boost is already active the button is absent, so the macro simply
   keeps scanning until the next spawn.

---

## Testing

```bash
.venv-linux/bin/python -m unittest tests.test_linux_port -v
```

16 tests, all offline. Three use the real screenshots in `tests/fixtures/`
(captured at 14:18, 14:49, and a live frame) and assert exactly one disc per
frame at its measured centre. The rest cover rejection of coins, HUD pills,
huge amber walls, glyph-less discs, scale invariance at 720p/1080p/1440p,
ROI offsetting, jitter clamping, and config completeness.

---

## Troubleshooting

- **`detection: not present`** — the button has not spawned yet; it appears
  every ~11-13 s. Use `--diagnose` while it is on screen to confirm.
- **`capture: FAIL`** — `grim` could not reach the compositor. The macro
  fills in `WAYLAND_DISPLAY` and `HYPRLAND_INSTANCE_SIGNATURE` automatically;
  if it still fails, run `--diagnose` from a terminal inside your Hyprland
  session.
- **`cannot create uinput device`** — check `/dev/uinput` permissions and the
  `input` group membership, then re-login.
- **Hotkeys do nothing** — no readable keyboard was found; confirm group
  membership with `--diagnose` output.
- **Clicks land on the wrong spot** — verify the pointer offset by running
  `--dry-run` and comparing the reported coordinates with the disc on screen.

---

## Disclaimer

This project performs mouse input based purely on screen pixel analysis. It
does not read or modify game memory or files. Use automation at your own
discretion and in line with Roblox's terms of service.

## License

Released under the [MIT License](LICENSE).
