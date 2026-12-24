"""Follow Quickshell's generated Material roles without modifying desktop files."""
from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path

from materialyoucolor.dynamiccolor.material_dynamic_colors import MaterialDynamicColors
from materialyoucolor.hct import Hct
from materialyoucolor.scheme.scheme_tonal_spot import SchemeTonalSpot
from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal
from PySide6.QtGui import QColor

FALLBACK = {
    "light": {
        "surface": "#fff8f1", "container": "#f5ece0", "high": "#eee4d7",
        "text": "#241a0d", "muted": "#625746", "primary": "#775a19",
        "onPrimary": "#ffffff", "primaryContainer": "#f5dfae", "outline": "#d3c5b1",
        "error": "#9e2526", "errorContainer": "#ffdad6", "success": "#405c29",
    },
    "dark": {
        "surface": "#17130e", "container": "#211d17", "high": "#2c271f",
        "text": "#eee1cf", "muted": "#d1c4b0", "primary": "#edc16b",
        "onPrimary": "#402d00", "primaryContainer": "#44351b", "outline": "#514738",
        "error": "#ffb4ab", "errorContainer": "#522523", "success": "#bbd1a0",
    },
}
ROLE_KEYS = {
    "surface": "surface", "container": "surface_container", "high": "surface_container_high",
    "text": "on_surface", "muted": "on_surface_variant", "primary": "primary",
    "onPrimary": "on_primary", "primaryContainer": "primary_container",
    "outline": "outline_variant", "error": "error", "errorContainer": "error_container",
}


def _hex(value) -> str:
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        raise ValueError("Expected an opaque RGB color.")
    if any(character not in "0123456789abcdefABCDEF" for character in value[1:]):
        raise ValueError("Invalid RGB color.")
    return value.lower()


def _luminance(value: str) -> float:
    color = QColor(value)
    rgb = (color.redF(), color.greenF(), color.blueF())
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    return sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722), strict=True))


def _readable(roles: dict) -> bool:
    pairs = (("text", "surface"), ("muted", "surface"), ("text", "container"),
             ("text", "high"), ("text", "primaryContainer"), ("onPrimary", "primary"))
    for foreground, background in pairs:
        a, b = sorted((_luminance(roles[foreground]), _luminance(roles[background])))
        if (b + 0.05) / (a + 0.05) < 4.5:
            return False
    return True


def wallpaper_palettes(data: dict) -> dict:
    """Keep matching desktop roles; generate a safe opposite-mode Material palette."""
    if not isinstance(data, dict):
        raise TypeError("Expected a Material color object.")
    desktop = {role: _hex(data.get(key)) for role, key in ROLE_KEYS.items()}
    seed = _hex(data.get("primary_paletteKeyColor", data.get("primary_fixed", desktop["primary"])))
    source = Hct.from_int(0xff000000 | int(seed[1:], 16))
    palettes = {}
    for mode in ("light", "dark"):
        scheme = SchemeTonalSpot(source, mode == "dark", 0.0, spec_version="2021")
        roles = {
            role: f"#{getattr(MaterialDynamicColors, key).get_argb(scheme) & 0xffffff:06x}"
            for role, key in ROLE_KEYS.items()
        }
        roles["success"] = FALLBACK[mode]["success"]
        palettes[mode] = roles
    mode = "dark" if QColor(desktop["surface"]).lightnessF() < 0.5 else "light"
    if _readable(desktop):
        palettes[mode].update(desktop)
    for roles in palettes.values():
        # Supporting status text shares the active panel's tinted background.
        # Newer desktop schemes can make that pairing too faint for small text.
        for background in ("surface", "container", "primaryContainer"):
            a, b = sorted((_luminance(roles["muted"]), _luminance(roles[background])))
            if (b + 0.05) / (a + 0.05) < 4.5:
                roles["muted"] = roles["text"]
                break
    # Some newer Material schemes use an error accent with only 3:1 contrast
    # on its container. Notices contain small text, so use the paired ink there.
    for mode, roles in palettes.items():
        a, b = sorted((_luminance(roles["error"]), _luminance(roles["errorContainer"])))
        if (b + 0.05) / (a + 0.05) < 4.5:
            roles["error"] = "#ffdad6" if mode == "dark" else "#410002"
    return palettes


class DesktopPalette(QObject):
    changed = Signal()

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        self._path = state / "quickshell/user/generated/colors.json"
        self.palettes = deepcopy(FALLBACK)
        self.source = "Built-in amber"
        self._watcher = QFileSystemWatcher(self)
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(120)
        self._reload_timer.timeout.connect(self._reload)
        self._watcher.fileChanged.connect(self._schedule_reload)
        self._watcher.directoryChanged.connect(self._schedule_reload)
        self._reload()

    def _schedule_reload(self, _path: str) -> None:
        self._reload_timer.start()

    def _watch(self) -> None:
        # Atomic replacements drop file watches. The nearest existing directory
        # also lets a palette created after the application starts be discovered.
        directory = self._path.parent
        while not directory.is_dir() and directory != directory.parent:
            directory = directory.parent
        desired = {str(directory)}
        if self._path.is_file():
            desired.add(str(self._path))
        current = set(self._watcher.files() + self._watcher.directories())
        if desired - current:
            self._watcher.addPaths(sorted(desired - current))
        if current - desired:
            self._watcher.removePaths(sorted(current - desired))

    def _reload(self) -> None:
        self._watch()
        try:
            with self._path.open(encoding="utf-8") as stream:
                text = stream.read(65537)
            if len(text) > 65536:
                return
            palettes = wallpaper_palettes(json.loads(text))
        except (OSError, UnicodeError, ValueError, TypeError):
            # A generator can briefly remove/truncate its output. Keep last-good
            # colors instead of flashing amber or failing an active macro session.
            return
        if palettes != self.palettes:
            self.palettes = palettes
            self.source = "Quickshell wallpaper"
            self.changed.emit()
