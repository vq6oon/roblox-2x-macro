"""Screen capture and window queries for Wayland/Hyprland.

Uses grim for frames and hyprctl for window state. Everything degrades
gracefully when a backend is missing so the detection tests stay offline.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
from dataclasses import dataclass

import numpy as np
from PIL import Image

GRIM = shutil.which("grim") or "/usr/bin/grim"
HYPRCTL = shutil.which("hyprctl") or "/usr/bin/hyprctl"


def _runtime_env() -> dict:
    """Environment for grim/hyprctl, which need the session's Wayland socket."""
    env = dict(os.environ)
    runtime = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    env["XDG_RUNTIME_DIR"] = runtime

    if not env.get("WAYLAND_DISPLAY"):
        for candidate in ("wayland-1", "wayland-0"):
            if os.path.exists(os.path.join(runtime, candidate)):
                env["WAYLAND_DISPLAY"] = candidate
                break

    if not env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        try:
            entries = sorted(os.listdir(os.path.join(runtime, "hypr")))
            if entries:
                env["HYPRLAND_INSTANCE_SIGNATURE"] = entries[0]
        except OSError:
            pass
    return env


@dataclass
class Output:
    name: str
    width: int
    height: int
    x: int = 0
    y: int = 0
    scale: float = 1.0
    focused: bool = False


def _hypr_json(*args: str) -> object:
    try:
        out = subprocess.run([HYPRCTL, *args, "-j"], capture_output=True, text=True,
                             timeout=5, env=_runtime_env())
        if out.returncode != 0:
            return None
        return json.loads(out.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def list_outputs() -> list[Output]:
    data = _hypr_json("monitors")
    if not isinstance(data, list):
        return []
    outs = []
    for m in data:
        outs.append(Output(
            name=str(m.get("name", "")),
            width=int(m.get("width", 0)),
            height=int(m.get("height", 0)),
            x=int(m.get("x", 0)),
            y=int(m.get("y", 0)),
            scale=float(m.get("scale", 1.0)),
            focused=bool(m.get("focused")),
        ))
    return outs


def primary_output() -> Output | None:
    outs = list_outputs()
    if not outs:
        return None
    for o in outs:
        if o.focused:
            return o
    return outs[0]


def screen_rect() -> tuple[int, int, int, int]:
    """Full frame rect as (x, y, w, h) in logical pixels."""
    o = primary_output()
    if o is None or o.width <= 0 or o.height <= 0:
        return (0, 0, 1920, 1080)
    return (o.x, o.y, o.width, o.height)


def active_window() -> tuple[str, str, int]:
    """Return (class, title, workspace_id) of the focused window."""
    data = _hypr_json("activewindow")
    if not isinstance(data, dict) or not data:
        return ("", "", -1)
    ws = data.get("workspace") or {}
    return (
        str(data.get("class", "")),
        str(data.get("title", "")),
        int(ws.get("id", -1)),
    )


def find_window_class(target_class: str) -> dict | None:
    data = _hypr_json("clients")
    if not isinstance(data, list):
        return None
    target = target_class.lower()
    for c in data:
        if str(c.get("class", "")).lower() == target:
            return c
    return None


def is_game_focused(target_class: str, keywords: list[str]) -> bool:
    cls, title, _ws = active_window()
    if target_class and cls.lower() == target_class.lower():
        return True
    low = title.lower()
    return any(k.lower() in low for k in keywords if k)


def ensure_game_workspace(target_class: str) -> bool:
    """Switch to the workspace holding the game so grim can see it.

    grim only captures the visible workspace, so the macro must not run
    blind on another workspace. Returns True when the game is focused.
    """
    if is_game_focused(target_class, []):
        return True
    win = find_window_class(target_class)
    if not win:
        return False
    ws = (win.get("workspace") or {}).get("id")
    if ws is None:
        return False
    try:
        subprocess.run([HYPRCTL, "dispatch", "workspace", str(ws)],
                       capture_output=True, timeout=5, env=_runtime_env())
    except (OSError, subprocess.SubprocessError):
        return False
    return is_game_focused(target_class, [])


def grab_rgb(region: tuple[int, int, int, int] | None = None) -> np.ndarray | None:
    """Capture the screen (or a region) as an RGB numpy array."""
    cmd = [GRIM, "-t", "jpeg", "-q", "92"]
    if region is not None:
        x, y, w, h = region
        if w <= 0 or h <= 0:
            return None
        cmd += ["-g", f"{int(x)},{int(y)} {int(w)}x{int(h)}"]
    out = subprocess.run(cmd + ["-"], capture_output=True, timeout=10, env=_runtime_env())
    if out.returncode != 0 or not out.stdout:
        return None
    try:
        img = Image.open(io.BytesIO(out.stdout)).convert("RGB")
    except OSError:
        return None
    return np.asarray(img)


def capture_available() -> bool:
    return os.path.exists(GRIM) and _hypr_json("activewindow") is not None
