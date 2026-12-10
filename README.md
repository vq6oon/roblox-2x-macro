# Snipe an Animal - Roblox 2x Training Macro

[![CI](https://github.com/krispypasta/snipe-an-animal-roblox-2x-training-macro/actions/workflows/ci.yml/badge.svg)](https://github.com/krispypasta/snipe-an-animal-roblox-2x-training-macro/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

Automated Python vision macro for **Snipe an Animal** on Roblox. Walk to a training spot manually, start training, and toggle the macro on to click the floating purple `x2` training speed boost button with strict shape verification and small-radius click control.

---

## Features

- **Dual-Stage Target Verification**: Isolates 4-connected purple clusters, checks circular aspect ratio and scaled area bounds, and requires the yellow pointing hand icon inside the center so leaderboard headers and other purple UI elements are ignored.
- **Safe-Zone & Local-ROI Modes**: Scans only the central playfield in `safe_zone` mode (excluding `Shop`, `Index`, `LEAVE`, `LUCKY SNIPE`, and `x2 RANGE`) or restricts detection to a calibrated radius in `local_roi` mode.
- **Small Click Jitter**: Targets the detected button center within a configurable `5` px offset clamped inside the button bounding box.
- **Humanized Interval**: Randomizes delay between `100` and `200` ms per click with a `25` ms Win32 `SendInput` hold.
- **Process-Verified Auto-Pause**: Confirms the foreground window belongs to a Roblox executable (`RobloxPlayerBeta.exe`, `RobloxStudioBeta.exe`, `Windows10Universal.exe`, or `ApplicationFrameHost.exe` with `"Roblox"` in the title) before scanning or clicking.
- **Global Hotkeys with Modifier Guard**: Ignores `Ctrl` and `Alt` combinations so OS and app shortcuts never toggle or exit the macro accidentally.

---

## How It Works

```text
[Roblox Focused?] --No--> [PAUSED - Roblox not focused]
       |
      Yes
       v
[Capture ROI via mss] --> [Purple Cluster + Yellow Hand Check]
                                 |
                    +------------+------------+
                    |                         |
                  Found                   Not Found
                    |                         |
                    v                         v
     [Center + <=5px Jitter]         [Wait scan_interval_ms]
                    |
                    v
    [Win32 SendInput Click] --> [Wait 100-200 ms]
```

1. Move your character to a training spot in **Snipe an Animal** and start training manually.
2. Start the macro via `run_macro.bat`.
3. Press `H` to start auto-clicking the `2x` purple boost button whenever it appears inside the scan region.

---

## Project Structure

```text
macro-snipe-an-animal/
├── .github/workflows/ci.yml   # Windows CI matrix (syntax check + unit tests)
├── config.json                # Runtime configuration and hotkeys
├── detector.py                # ROI calculation, cluster isolation, and button detection
├── macro.py                   # Main loop, global hotkey listener, calibration, and CLI
├── win_input.py               # Win32 SendInput, DPI awareness, and process focus guard
├── test_macro.py              # Offline unit test suite (16 tests)
├── requirements.txt           # Python dependencies (mss, numpy, pynput, pillow)
├── run_macro.bat              # One-click launcher with automatic .venv setup
└── LICENSE                    # MIT License
```

---

## Quick Start

### Prerequisites

- Windows 10 or Windows 11
- Python 3.10 or newer
- Internet access on first launch to install packages from `requirements.txt`

### Run

Double-click `run_macro.bat`. On first launch it automatically creates `.venv`, installs dependencies, and starts `macro.py`.

To set up and run manually from a terminal:

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python.exe macro.py
```

---

## Hotkeys

| Key | Action |
| :--- | :--- |
| `H` | Toggle macro ON / OFF |
| `K` | Calibrate `anchor_x` / `anchor_y` to current cursor position and save to `config.json` |
| `Backspace` | Stop and exit the macro |

Hotkeys are configurable under `"hotkeys"` in `config.json`.

---

## Configuration (`config.json`)

| Key | Default | Description |
| :--- | :--- | :--- |
| `mode` | `"safe_zone"` | `"safe_zone"` scans central playfield; `"local_roi"` scans within `search_radius_px` around calibrated anchor |
| `search_radius_px` | `75` | Local scan radius in pixels for `"local_roi"` mode |
| `safe_zone_box` | `0.11, 0.13, 0.76, 0.83` | Normalized (`0.0`-`1.0`) window region scanned in `"safe_zone"` mode |
| `click_jitter_radius_px` | `5` | Maximum random pixel offset around the detected center |
| `click_interval_min_ms` | `100` | Minimum delay between clicks in milliseconds |
| `click_interval_max_ms` | `200` | Maximum delay between clicks in milliseconds |
| `click_hold_ms` | `25` | Left-button hold duration in milliseconds |
| `require_roblox_focus` | `true` | Auto-pauses when Roblox is not the active foreground window |

---

## Testing & Verification

Run the offline unit test suite:

```bat
.venv\Scripts\python.exe -m unittest test_macro.py -v
```

Test detection on a static screenshot without launching the live clicker:

```bat
.venv\Scripts\python.exe macro.py --test-image path\to\screenshot.png
.venv\Scripts\python.exe macro.py --test-image path\to\screenshot.png --mode local_roi --anchor 260 187
```

---

## Troubleshooting

- **Clicks do not register in Roblox**: If `RobloxPlayerBeta.exe` is running as Administrator, Windows UIPI blocks input from standard processes. Right-click `run_macro.bat` and select **Run as administrator**.
- **`Backspace` drops held items**: In Roblox, `Backspace` also drops equipped tools. Change `"quit"` in `config.json` to `"f8"` or `"esc"` to avoid dropping items when exiting.

---

## Disclaimer

This project automates desktop mouse input using screen pixel analysis only and does not read or modify game memory. Use automation tools at your own discretion in accordance with game and platform rules.

## License

Released under the [MIT License](LICENSE).
