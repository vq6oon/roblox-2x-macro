"""Pointer and keyboard control for Wayland via a private uinput device.

Why not ydotool: its absolute coordinates are mangled by Hyprland's pointer
acceleration (a request for (400,300) landed on (801,601)). A raw uinput
absolute pointer is mapped 1:1 by libinput, measured at a constant -1 px
offset that ABS_OFFSET below compensates. Clicks go through the same device,
so the pointer never performs a relative move and acceleration never applies.
"""
from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass

ABS_OFFSET = 1  # measured constant: requested (100,100) -> cursor (99,99)

try:
    from evdev import AbsInfo, UInput
    from evdev import ecodes as e
except ImportError as exc:  # pragma: no cover - only when deps are missing
    raise ImportError(
        "python-evdev is required for the Linux input backend: "
        "uv pip install evdev (and add your user to the 'input' group)"
    ) from exc


class InputBackendError(RuntimeError):
    pass


@dataclass
class PointerInfo:
    x: int
    y: int


class AbsolutePointer:
    """A virtual absolute pointer, created on demand and closed on exit."""

    def __init__(self, width: int, height: int, name: str = "throw-for-baddies-macro") -> None:
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self._ui = None
        self._name = name

    def open(self) -> None:
        if self._ui is not None:
            return
        cap = {
            e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT],
            e.EV_ABS: [
                (e.ABS_X, AbsInfo(0, 0, self.width, 0, 0, 0)),
                (e.ABS_Y, AbsInfo(0, 0, self.height, 0, 0, 0)),
            ],
        }
        try:
            self._ui = UInput(cap, name=self._name, version=1)
        except (OSError, PermissionError) as exc:
            raise InputBackendError(
                f"cannot create uinput device ({exc}); "
                "check /dev/uinput permissions and the 'input' group"
            ) from exc
        time.sleep(0.35)  # let libinput register the new seat device

    def close(self) -> None:
        if self._ui is not None:
            try:
                self._ui.close()
            finally:
                self._ui = None

    def __enter__(self) -> "AbsolutePointer":
        self.open()
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    @property
    def is_open(self) -> bool:
        return self._ui is not None

    def move_to(self, x: int, y: int) -> None:
        if self._ui is None:
            raise InputBackendError("pointer not opened")
        tx = max(0, min(self.width - 1, int(x) - ABS_OFFSET))
        ty = max(0, min(self.height - 1, int(y) - ABS_OFFSET))
        self._ui.write(e.EV_ABS, e.ABS_X, tx)
        self._ui.write(e.EV_ABS, e.ABS_Y, ty)
        self._ui.syn()

    def click_at(self, x: int, y: int, hold_ms: int = 28) -> None:
        """Move, settle, press, hold, release. Never uses relative motion."""
        self.move_to(x, y)
        time.sleep(0.012)
        self._ui.write(e.EV_KEY, e.BTN_LEFT, 1)
        self._ui.syn()
        time.sleep(max(0.008, hold_ms / 1000.0))
        self._ui.write(e.EV_KEY, e.BTN_LEFT, 0)
        self._ui.syn()


def order_backend_ok() -> tuple[bool, str]:
    """Diagnostic for the CLI: can this machine actually click?"""
    if not os.path.exists("/dev/uinput"):
        return False, "/dev/uinput missing (load the uinput module)"
    try:
        with AbsolutePointer(1920, 1080, name="tfb-macro-probe") as p:
            p.move_to(5, 5)
        return True, "uinput pointer OK"
    except InputBackendError as exc:
        return False, str(exc)


def beep(kind: str, enabled: bool = True) -> None:
    """Short audible feedback using the desktop bell where available."""
    if not enabled:
        return
    freq = {"on": 880, "off": 520, "found": 1040, "quit": 400}.get(kind)
    if freq is None:
        return
    try:
        subprocess.Popen(
            ["paplay", "--volume=20000",
             "/usr/share/sounds/freedesktop/stereo/complete.oga"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass
