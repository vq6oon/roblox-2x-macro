import argparse
import json
import math
import os
from pathlib import Path
import random
import sys
import tempfile
import threading
import time

import mss
from mss.exception import ScreenShotError
import numpy as np
from PIL import Image
from pynput import keyboard

from detector import (
    calibrate_near_cursor,
    clamp_rect,
    compute_roi,
    detect_live,
    detect_purple_button_in_rgb,
    is_point_in_safe_zone,
)
from win_input import (
    beep_status,
    click_at,
    enable_dpi_awareness,
    get_cursor_pos,
    get_foreground_window_info,
    get_virtual_screen_rect,
    get_window_client_rect,
    is_ctrl_or_alt_held,
    is_key_physically_down,
    is_target_window_active,
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.json"


def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_config(path: Path, config: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".cfg_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
            f.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _key_token(key) -> str:
    vk = getattr(key, "vk", None)
    if vk is not None:
        return f"vk:{vk}"
    name = getattr(key, "name", None)
    if name:
        return f"name:{name.lower()}"
    char = getattr(key, "char", None)
    if char:
        return f"char:{char.lower()}"
    return str(key)


def _matches_hotkey(key, configured: str) -> bool:
    target = configured.strip().lower()
    name = getattr(key, "name", None)
    if name and name.lower() == target:
        return True

    vk = getattr(key, "vk", None)
    if target == "backspace":
        return key == keyboard.Key.backspace or vk == 0x08
    if target == "esc" or target == "escape":
        return key == keyboard.Key.esc or vk == 0x1B
    if len(target) == 1:
        if ("a" <= target <= "z") or ("0" <= target <= "9"):
            expected_vk = ord(target.upper())
            if vk == expected_vk:
                return True
        char = getattr(key, "char", None)
        return bool(char and char.lower() == target)
    return False


def _get_capture_frame_rect(hwnd: int) -> tuple[int, int, int, int]:
    vrect = get_virtual_screen_rect()
    if hwnd:
        crect = get_window_client_rect(hwnd)
        if crect is not None:
            clamped = clamp_rect(crect, vrect)
            if clamped is not None:
                return clamped
    return vrect


def _jittered_point(
    cx: int,
    cy: int,
    bbox: tuple[int, int, int, int],
    jitter_radius: int,
) -> tuple[int, int]:
    if jitter_radius <= 0:
        return cx, cy
    angle = random.uniform(0.0, 2.0 * math.pi)
    dist = math.sqrt(random.uniform(0.0, 1.0)) * float(jitter_radius)
    tx = int(round(cx + math.cos(angle) * dist))
    ty = int(round(cy + math.sin(angle) * dist))
    x1, y1, x2, y2 = bbox
    margin = 4 if (x2 - x1) > 12 and (y2 - y1) > 12 else 0
    tx = max(x1 + margin, min(x2 - 1 - margin, tx))
    ty = max(y1 + margin, min(y2 - 1 - margin, ty))
    return tx, ty


def run_test_image(
    image_path: Path,
    config: dict,
    mode_override: str | None = None,
    anchor_override: tuple[int, int] | None = None,
    expect_none: bool = False,
) -> int:
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img)
    h, w, _ = arr.shape
    frame_rect = (0, 0, w, h)

    test_cfg = dict(config)
    if anchor_override is not None:
        test_cfg["anchor_x"] = anchor_override[0]
        test_cfg["anchor_y"] = anchor_override[1]

    roi = compute_roi(frame_rect, test_cfg, mode_override=mode_override)
    if roi is None:
        print("ERROR: Invalid ROI")
        return 1

    rx, ry, rw, rh = roi
    crop = arr[ry : ry + rh, rx : rx + rw]
    res = detect_purple_button_in_rgb(
        rgb=crop,
        roi_origin=(rx, ry),
        frame_height=h,
        config=test_cfg,
        mode_override=mode_override,
    )

    mode_used = mode_override or test_cfg.get("mode", "safe_zone")
    print(f"Image : {image_path} ({w}x{h}) | mode={mode_used} | roi=({rx},{ry},{rw},{rh})")
    if res.found:
        print(
            f"FOUND : center=({res.center_x}, {res.center_y}) bbox={res.bbox} "
            f"purple={res.purple_pixels} yellow={res.yellow_pixels} score={res.score:.1f}"
        )
        return 1 if expect_none else 0
    print(f"NOT FOUND : {res.reason}")
    return 0 if expect_none else 1


def run_live_macro(config_path: Path, config: dict) -> int:
    enable_dpi_awareness()

    hotkeys = config.get("hotkeys", {})
    hk_toggle = str(hotkeys.get("toggle", "h"))
    hk_calibrate = str(hotkeys.get("calibrate", "k"))
    hk_quit = str(hotkeys.get("quit", "backspace"))

    beep_on = bool(config.get("beep_feedback", True))
    require_focus = bool(config.get("require_roblox_focus", True))
    keywords = list(config.get("target_window_keywords", ["Roblox"]))
    process_names = list(config.get("target_process_names", []))
    jitter_r = int(config.get("click_jitter_radius_px", 5))
    hold_ms = int(config.get("click_hold_ms", 25))
    scan_ms = max(10, int(config.get("scan_interval_ms", 30)))

    min_iv = int(config.get("click_interval_min_ms", config.get("click_interval_ms", 100)))
    max_iv = int(config.get("click_interval_max_ms", max(min_iv, 200)))
    if max_iv < min_iv:
        min_iv, max_iv = max_iv, min_iv

    state_lock = threading.Lock()
    active = False
    calibrate_event = threading.Event()
    quit_event = threading.Event()
    pressed_tokens: dict[str, tuple[int | None, float]] = {}

    def _prune_pressed_locked(now: float) -> None:
        stale = [
            tok
            for tok, (vk, ts) in pressed_tokens.items()
            if (vk is not None and not is_key_physically_down(vk))
            or (vk is None and (now - ts) > 0.6)
        ]
        for tok in stale:
            pressed_tokens.pop(tok, None)

    def on_press(key) -> bool | None:
        nonlocal active
        if is_ctrl_or_alt_held():
            return None

        tok = _key_token(key)
        vk = getattr(key, "vk", None)
        now = time.monotonic()
        with state_lock:
            _prune_pressed_locked(now)
            if tok in pressed_tokens:
                return None
            pressed_tokens[tok] = (vk, now)

        if _matches_hotkey(key, hk_quit):
            quit_event.set()
            beep_status("quit", beep_on)
            return False

        if _matches_hotkey(key, hk_toggle):
            with state_lock:
                active = not active
                is_on = active
            beep_status("on" if is_on else "off", beep_on)
            print(f"\n[TOGGLE] Macro {'ON' if is_on else 'OFF'}")
        elif _matches_hotkey(key, hk_calibrate):
            calibrate_event.set()
        return None

    def on_release(key) -> None:
        tok = _key_token(key)
        with state_lock:
            pressed_tokens.pop(tok, None)

    print("=== Roblox Purple Button Macro ===")
    print(f"Mode        : {config.get('mode', 'safe_zone')}")
    print(f"Interval    : {min_iv}-{max_iv} ms | Click jitter: <= {jitter_r} px")
    print(f"Auto-pause  : {'ON (Roblox focused)' if require_focus else 'OFF'}")
    print(f"Hotkeys     : [{hk_toggle.upper()}] ON/OFF | [{hk_calibrate.upper()}] Calibrate | [{hk_quit.upper()}] Quit")
    print("Initial     : [OFF]\n")

    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.start()

    last_status = ""
    click_count = 0
    uipi_warned = False

    try:
        with mss.MSS() as sct:
            while not quit_event.is_set():
                with state_lock:
                    _prune_pressed_locked(time.monotonic())

                if calibrate_event.is_set():
                    calibrate_event.clear()
                    cx, cy = get_cursor_pos()
                    hwnd, _ = get_foreground_window_info()
                    rect = _get_capture_frame_rect(hwnd)
                    try:
                        found, cal_res = calibrate_near_cursor(sct, (cx, cy), rect, config)
                    except ScreenShotError as exc:
                        beep_status("calibrate_miss", beep_on)
                        print(f"\n[CALIBRATION FAILED] Unable to read screen ({exc}).")
                        last_status = ""
                        continue
                    if found:
                        config["anchor_x"] = cal_res.center_x
                        config["anchor_y"] = cal_res.center_y
                        save_config(config_path, config)
                        beep_status("calibrate_ok", beep_on)
                        print(
                            f"\n[CALIBRATION OK] Purple button found at ({cal_res.center_x}, {cal_res.center_y}) "
                            f"(purple={cal_res.purple_pixels}, yellow={cal_res.yellow_pixels}). Saved to config.json."
                        )
                        if config.get("mode", "safe_zone") == "safe_zone" and not is_point_in_safe_zone(
                            cal_res.center_x, cal_res.center_y, rect, config
                        ):
                            print(
                                "[NOTE] Button position is outside safe_zone_box (protected HUD area). "
                                "Switch 'mode' to 'local_roi' or adjust 'safe_zone_box' in config.json if it needs clicking."
                            )
                    else:
                        config["anchor_x"] = cx
                        config["anchor_y"] = cy
                        save_config(config_path, config)
                        beep_status("calibrate_miss", beep_on)
                        print(
                            f"\n[CALIBRATION] Anchor saved at ({cx}, {cy}), "
                            f"but no purple button was visible under cursor ({cal_res.reason})."
                        )
                    last_status = ""

                with state_lock:
                    is_on = active

                if not is_on:
                    status = f"[OFF] Press {hk_toggle.upper()} to start"
                    if status != last_status:
                        print(status)
                        last_status = status
                    quit_event.wait(0.05)
                    continue

                if require_focus and not is_target_window_active(keywords, process_names):
                    status = "[PAUSED - Roblox not focused]"
                    if status != last_status:
                        print(status)
                        last_status = status
                    quit_event.wait(0.08)
                    continue

                hwnd, _ = get_foreground_window_info()
                frame_rect = _get_capture_frame_rect(hwnd)
                try:
                    res = detect_live(sct, frame_rect, config)
                except ScreenShotError:
                    status = "[PAUSED - Waiting for screen access]"
                    if status != last_status:
                        print(status)
                        last_status = status
                    quit_event.wait(0.25)
                    continue

                if res.found:
                    with state_lock:
                        still_on = active
                    if not still_on or (require_focus and not is_target_window_active(keywords, process_names)):
                        continue
                    tx, ty = _jittered_point(res.center_x, res.center_y, res.bbox, jitter_r)
                    clicked = click_at(tx, ty, hold_ms=hold_ms)
                    if not clicked:
                        if not uipi_warned:
                            print(
                                "[WARNING] Click blocked by Windows UIPI. "
                                "Run the macro as Administrator if Roblox runs as Administrator."
                            )
                            uipi_warned = True
                        quit_event.wait(0.25)
                        continue
                    click_count += 1
                    if last_status != "[ON - Clicking]":
                        print(f"[ON - Clicking] target=({tx}, {ty}) total={click_count}")
                        last_status = "[ON - Clicking]"
                    wait_s = random.uniform(min_iv, max_iv) / 1000.0
                    quit_event.wait(wait_s)
                else:
                    status = "[ON - Searching for purple button...]"
                    if status != last_status:
                        print(status)
                        last_status = status
                    quit_event.wait(scan_ms / 1000.0)
    except KeyboardInterrupt:
        pass
    finally:
        quit_event.set()
        listener.stop()
        print("\n[EXIT] Macro stopped cleanly.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Roblox Purple Button Macro")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Path to config.json")
    parser.add_argument("--test-image", type=Path, default=None, help="Run offline detection on an image file")
    parser.add_argument("--mode", choices=["safe_zone", "local_roi"], default=None, help="Override mode during --test-image")
    parser.add_argument("--anchor", type=int, nargs=2, metavar=("X", "Y"), default=None, help="Override anchor during --test-image")
    parser.add_argument("--expect-none", action="store_true", help="Negative test: return 0 when no button is detected")
    args = parser.parse_args()

    config = load_config(args.config)
    if args.test_image is not None:
        return run_test_image(
            image_path=args.test_image,
            config=config,
            mode_override=args.mode,
            anchor_override=tuple(args.anchor) if args.anchor else None,
            expect_none=args.expect_none,
        )

    return run_live_macro(args.config, config)


if __name__ == "__main__":
    sys.exit(main())
