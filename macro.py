"""Throw for Baddies - Roblox boost macro (Linux / Wayland edition).

Watches the playfield for the amber "x2" boost disc and clicks it the moment
it appears. Pure pixel detection: no memory reads, no injection.

Hotkeys are read straight from /dev/input because pynput is X11-only and this
target runs under Hyprland/Wayland inside Sober (Flatpak).
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
from pathlib import Path
import random
import select
import sys
import tempfile
import threading
import time
from collections.abc import Callable

import numpy as np
from PIL import Image

from detector import compute_roi, detect_boost_disc_in_rgb, detect_in_frame
import wayland_capture as cap
import wayland_input as winput

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.json"

# Linux keycodes -> readable names for the hotkey config.
KEYCODES = {
    "f6": 64, "h": 35, "k": 37, "f8": 66, "f9": 67, "esc": 1, "escape": 1,
    "space": 57, "backspace": 14, "enter": 28, "tab": 15,
    "1": 2, "2": 3, "3": 4, "4": 5, "5": 6,
    "6": 7, "7": 8, "8": 9, "9": 10, "0": 11,
}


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


def _jittered_point(
    cx: int,
    cy: int,
    bbox: tuple[int, int, int, int],
    jitter_radius: int,
) -> tuple[int, int]:
    """Small random offset from center, clamped inside the disc bbox."""
    if jitter_radius <= 0:
        return cx, cy
    angle = random.uniform(0.0, 2.0 * math.pi)
    dist = math.sqrt(random.uniform(0.0, 1.0)) * float(jitter_radius)
    tx = int(round(cx + math.cos(angle) * dist))
    ty = int(round(cy + math.sin(angle) * dist))
    x1, y1, x2, y2 = bbox
    margin = 6 if (x2 - x1) > 30 and (y2 - y1) > 30 else 0
    tx = max(x1 + margin, min(x2 - 1 - margin, tx))
    ty = max(y1 + margin, min(y2 - 1 - margin, ty))
    return tx, ty


def hotkey_code(name: str) -> int | None:
    return KEYCODES.get(str(name).strip().lower())


class HotkeyListener(threading.Thread):
    """Reads key presses from every readable keyboard device."""

    def __init__(self, toggle_name: str, quit_name: str, on_toggle, on_quit) -> None:
        super().__init__(daemon=True)
        self.toggle_code = hotkey_code(toggle_name)
        self.quit_code = hotkey_code(quit_name)
        self.on_toggle = on_toggle
        self.on_quit = on_quit
        self._stop_event = threading.Event()
        self._devices: list = []
        self.warnings: list[str] = []

    def _open_devices(self) -> None:
        import evdev
        from evdev import ecodes as e
        for path in sorted(glob.glob("/dev/input/event*")):
            try:
                dev = evdev.InputDevice(path)
            except (OSError, PermissionError):
                continue
            try:
                caps = dev.capabilities(absinfo=False)
            except OSError:
                dev.close()
                continue
            keys = caps.get(e.EV_KEY, [])
            # Only real keyboards: must have letters and a function key.
            if e.KEY_A in keys and e.KEY_SPACE in keys and e.KEY_F8 in keys:
                name = dev.name or ""
                if "ydotoold" in name or "macro" in name.lower():
                    dev.close()
                    continue
                self._devices.append(dev)
            else:
                dev.close()
        if not self._devices:
            self.warnings.append(
                "no readable keyboard found; hotkeys disabled. "
                "Add your user to the 'input' group and re-login."
            )

    def run(self) -> None:
        from evdev import ecodes as e
        try:
            self._open_devices()
            while not self._stop_event.is_set() and self._devices:
                try:
                    r, _, _ = select.select(self._devices, [], [], 0.25)
                except (OSError, ValueError):
                    self._stop_event.wait(0.1)
                    self._devices = [d for d in self._devices if _device_ok(d)]
                    continue
                for dev in r:
                    try:
                        for event in dev.read():
                            if event.type != e.EV_KEY or event.value != 1:
                                continue
                            if self.toggle_code is not None and event.code == self.toggle_code:
                                self.on_toggle()
                            elif self.quit_code is not None and event.code == self.quit_code:
                                self.on_quit()
                    except OSError:
                        self._devices = [d for d in self._devices if _device_ok(d)]
        finally:
            for dev in self._devices:
                try:
                    dev.close()
                except OSError:
                    pass
            self._devices.clear()

    def stop(self) -> None:
        self._stop_event.set()


def _device_ok(dev) -> bool:
    try:
        return bool(dev.name)
    except OSError:
        return False


def run_test_image(image_path: Path, config: dict, expect_none: bool = False) -> int:
    """Offline detection check against a screenshot."""
    arr = np.asarray(Image.open(image_path).convert("RGB"))
    h, w, _ = arr.shape
    res = detect_in_frame(arr, (0, 0, w, h), config)
    print(f"Image : {image_path.name} ({w}x{h})")
    if res.found:
        print(f"FOUND : center=({res.center_x}, {res.center_y}) bbox={res.bbox} "
              f"disc={res.disc_pixels} white={res.white_pixels} score={res.score:.0f}")
        return 1 if expect_none else 0
    print(f"NOT FOUND : {res.reason}")
    return 0 if expect_none else 1


def _diagnose(config: dict) -> int:
    print("=== Backend diagnostics ===")
    ok, msg = winput.order_backend_ok()
    print(f"input      : {'OK' if ok else 'FAIL'} - {msg}")
    rect = cap.screen_rect()
    print(f"screen     : {rect}")
    outs = cap.list_outputs()
    for o in outs:
        print(f"  output   : {o.name} {o.width}x{o.height} scale={o.scale} focused={o.focused}")
    cls, title, ws = cap.active_window()
    print(f"active window: class={cls!r} title={title!r} workspace={ws}")
    target = str(config.get("target_window_class", "org.vinegarhq.Sober"))
    win = cap.find_window_class(target)
    print(f"game window : {'found' if win else 'NOT FOUND'} ({target})")
    if win:
        print(f"  on workspace {win.get('workspace', {}).get('id')}")
    rgb = cap.grab_rgb()
    if rgb is None:
        print("capture    : FAIL (grim returned nothing)")
        return 1
    print(f"capture    : OK {rgb.shape}")
    res = detect_in_frame(rgb, (rect[0], rect[1], rgb.shape[1], rgb.shape[0]), config)
    print(f"detection  : {'FOUND at (%d,%d)' % (res.center_x, res.center_y) if res.found else 'not present - ' + res.reason}")
    return 0


class MacroControl:
    """Thread-safe lifecycle shared by the CLI loop and desktop controller."""

    def __init__(self, active: bool = False) -> None:
        self._active = threading.Event()
        self.stopped = threading.Event()
        self._lock = threading.Lock()
        self.set_active(active)

    @property
    def active(self) -> bool:
        return self._active.is_set()

    def set_active(self, active: bool) -> None:
        with self._lock:
            if active and not self.stopped.is_set():
                self._active.set()
            else:
                self._active.clear()

    def toggle(self) -> bool:
        with self._lock:
            if self._active.is_set() or self.stopped.is_set():
                self._active.clear()
            else:
                self._active.set()
            return self.active

    def stop(self) -> None:
        with self._lock:
            self._active.clear()
            self.stopped.set()


def run_live(
    config_path: Path,
    config: dict,
    dry_run: bool = False,
    once: bool = False,
    start_active: bool = False,
    *,
    control: MacroControl | None = None,
    on_event: Callable[[dict], None] | None = None,
    listen_hotkeys: bool = True,
) -> int:
    hotkeys = config.get("hotkeys", {}) or {}
    hk_toggle = str(hotkeys.get("toggle", "f6"))
    hk_quit = str(hotkeys.get("quit", "f8"))
    beep_on = bool(config.get("beep_feedback", True))
    require_focus = bool(config.get("require_game_focus", True))
    keywords = list(config.get("target_window_keywords", ["Sober"]))
    target_class = str(config.get("target_window_class", "org.vinegarhq.Sober"))
    jitter_r = int(config.get("click_jitter_radius_px", 6))
    hold_ms = int(config.get("click_hold_ms", 28))
    scan_ms = max(10, int(config.get("scan_interval_ms", 40)))

    min_iv = int(config.get("click_interval_min_ms", 120))
    max_iv = int(config.get("click_interval_max_ms", 220))
    if max_iv < min_iv:
        min_iv, max_iv = max_iv, min_iv

    control = control if control is not None else MacroControl(dry_run or start_active)

    def publish(kind: str, **values) -> None:
        if on_event is not None:
            on_event({"type": kind, **values})

    def on_toggle() -> None:
        on = control.toggle()
        winput.beep("on" if on else "off", beep_on)
        print(f"\n[TOGGLE] Macro {'ON' if on else 'OFF'}", flush=True)
        publish("active", active=on)

    def on_quit() -> None:
        control.stop()
        winput.beep("quit", beep_on)
        print("\n[QUIT] stopping", flush=True)

    listener = None
    if listen_hotkeys:
        listener = HotkeyListener(hk_toggle, hk_quit, on_toggle, on_quit)
        listener.start()
        control.stopped.wait(0.3)

    print("=== Throw for Baddies - boost macro (Wayland) ===")
    print(f"Mode        : {config.get('mode', 'full')}")
    print(f"Interval    : {min_iv}-{max_iv} ms | jitter <= {jitter_r} px | hold {hold_ms} ms")
    print(f"Auto-pause  : {'ON (game must be focused)' if require_focus else 'OFF'}")
    print(f"Dry run     : {'YES (no clicks)' if dry_run else 'no'}")
    print(f"Hotkeys     : [{hk_toggle.upper()}] ON/OFF | [{hk_quit.upper()}] Quit")
    for warning in listener.warnings if listener is not None else []:
        print(f"[WARN] {warning}")
        publish("warning", message=warning)
    print(f"Initial     : [{'ON' if control.active else 'OFF'}]\n")
    publish("active", active=control.active)

    pointer = None
    clicks = 0
    detections = 0
    armed = True  # a fresh disc may be clicked once we see it
    last_status = ""
    last_action = 0.0
    started = time.time()

    def set_status(msg: str) -> None:
        nonlocal last_status
        if msg != last_status:
            print(msg, flush=True)
            last_status = msg
            publish("status", status=msg.split("]", 1)[0].lstrip("[").lower(),
                    message=msg, clicks=clicks, detections=detections)

    try:
        if control.stopped.is_set():
            return 0
        if not dry_run:
            try:
                rect = cap.screen_rect()
                pointer = winput.AbsolutePointer(rect[2], rect[3])
                pointer.open()
            except winput.InputBackendError as exc:
                print(f"[FATAL] {exc}")
                publish("error", message=str(exc))
                return 2

        while not control.stopped.is_set():
            if not control.active:
                set_status(f"[OFF] press {hk_toggle.upper()} to start")
                control.stopped.wait(0.05)
                continue

            if require_focus and not cap.is_game_focused(target_class, keywords):
                set_status("[PAUSED] game window not focused")
                control.stopped.wait(0.2)
                continue

            if time.time() - last_action < min_iv / 1000.0:
                control.stopped.wait(0.01)
                continue

            rect = cap.screen_rect()
            rgb = cap.grab_rgb()
            # A capture may block. Never click a frame obtained before a pause/stop.
            if control.stopped.is_set() or not control.active:
                continue
            if rgb is None:
                set_status("[PAUSED] screen capture failed")
                control.stopped.wait(0.25)
                continue

            res = detect_in_frame(rgb, (rect[0], rect[1], rgb.shape[1], rgb.shape[0]), config)
            if not res.found:
                was_armed = armed
                armed = True  # disc gone: a new spawn may be clicked
                if not was_armed:
                    print("[RE-ARM] boost consumed, waiting for next spawn", flush=True)
                set_status(f"[SEARCHING] {res.reason}")
                control.stopped.wait(scan_ms / 1000.0)
                continue

            if not armed:
                # Same disc still on screen: already clicked, do not spam it.
                set_status("[WAIT] boost already claimed")
                control.stopped.wait(scan_ms / 1000.0)
                continue

            tx, ty = _jittered_point(res.center_x, res.center_y, res.bbox, jitter_r)
            # The GUI may take focus during a capture; recheck before input.
            if require_focus and not cap.is_game_focused(target_class, keywords):
                set_status("[PAUSED] game window not focused")
                continue
            if control.stopped.is_set() or not control.active:
                continue
            detections += 1
            if dry_run:
                set_status(f"[DRY] would click ({tx},{ty}) disc={res.bbox}")
            else:
                pointer.click_at(tx, ty, hold_ms=hold_ms)
                clicks += 1
                set_status(f"[CLICK] ({tx},{ty}) total={clicks}")
                if once:
                    print("[ONCE] single click done, stopping")
                    armed = False
                    break
            armed = False
            last_action = time.time()
            control.stopped.wait(random.uniform(min_iv, max_iv) / 1000.0)

            if once and dry_run:
                break
    except KeyboardInterrupt:
        print("\n[INTERRUPT] stopping")
    finally:
        control.stop()
        if listener is not None:
            listener.stop()
        if pointer is not None:
            pointer.close()
        print(f"[EXIT] clicks={clicks} runtime={time.time() - started:.1f}s")
        publish("finished", clicks=clicks, detections=detections,
                runtime=time.time() - started)

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Throw for Baddies boost macro (Wayland)")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--test-image", type=Path, default=None, help="run detection on a screenshot")
    parser.add_argument("--expect-none", action="store_true", help="invert --test-image exit code")
    parser.add_argument("--diagnose", action="store_true", help="check capture/input/window backends")
    parser.add_argument("--dry-run", action="store_true", help="detect and report, never click")
    parser.add_argument("--once", action="store_true", help="stop after the first click")
    parser.add_argument("--start-on", action="store_true", help="start with the macro already enabled")
    args = parser.parse_args()

    config = load_config(args.config)

    if args.test_image is not None:
        return run_test_image(args.test_image, config, expect_none=args.expect_none)
    if args.diagnose:
        return _diagnose(config)

    return run_live(args.config, config, dry_run=args.dry_run, once=args.once, start_active=args.start_on)


if __name__ == "__main__":
    sys.exit(main())
