"""Translate the desktop form without losing advanced JSON configuration."""
from __future__ import annotations

from copy import deepcopy

from macro import hotkey_code

INTEGER_FIELDS = {
    "scan_interval_ms": (40, 10, 5000),
    "click_interval_min_ms": (120, 10, 10000),
    "click_interval_max_ms": (220, 10, 10000),
    "click_hold_ms": (28, 8, 2000),
    "click_jitter_radius_px": (6, 0, 100),
    "search_radius_px": (110, 40, 2000),
    "anchor_x": (960, -32767, 32767),
    "anchor_y": (540, -32767, 32767),
}


def form_values(config: dict) -> dict:
    hotkeys = config.get("hotkeys", {}) or {}
    values = {key: config.get(key, limits[0]) for key, limits in INTEGER_FIELDS.items()}
    values.update({
        "mode": config.get("mode", "full"),
        "require_game_focus": config.get("require_game_focus", True),
        "beep_feedback": config.get("beep_feedback", True),
        "target_window_class": config.get("target_window_class", "org.vinegarhq.Sober"),
        "target_window_keywords": ", ".join(config.get("target_window_keywords", ["Sober"])),
        "toggle_key": hotkeys.get("toggle", "f6"),
        "quit_key": hotkeys.get("quit", "f8"),
    })
    return values


def merge_settings(original: dict, values: dict) -> dict:
    """Validate first; never mutate the source or accept ambiguous hotkeys."""
    fields = form_values(original)
    fields.update(values)
    result = deepcopy(original)
    for key, (_default, low, high) in INTEGER_FIELDS.items():
        value = fields[key]
        label = key.replace("_", " ")
        if isinstance(value, bool) or isinstance(value, float) and not value.is_integer():
            raise ValueError(f"{label}: enter a whole number between {low} and {high}.")
        try:
            number = int(value)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"{label}: enter a whole number between {low} and {high}.") from exc
        if not low <= number <= high:
            raise ValueError(f"{label}: use a value between {low} and {high}.")
        result[key] = number
    if result["click_interval_min_ms"] > result["click_interval_max_ms"]:
        raise ValueError("Minimum click interval must not exceed the maximum.")
    if fields["mode"] not in ("full", "local_roi"):
        raise ValueError("Choose Full playfield or Local region for scan mode.")
    result["mode"] = fields["mode"]
    for key in ("require_game_focus", "beep_feedback"):
        if not isinstance(fields[key], bool):
            raise ValueError(f"{key.replace('_', ' ')} must be on or off.")  # noqa: TRY004
        result[key] = fields[key]
    result["target_window_class"] = str(fields["target_window_class"]).strip()
    if not result["target_window_class"]:
        raise ValueError("Target window class cannot be empty (default: org.vinegarhq.Sober).")
    result["target_window_keywords"] = [
        word.strip() for word in str(fields["target_window_keywords"]).split(",")
        if word.strip()
    ]
    hotkeys = deepcopy(result.get("hotkeys") or {})
    for name, field in (("toggle", "toggle_key"), ("quit", "quit_key")):
        key = str(fields[field]).strip().lower()
        if hotkey_code(key) is None:
            raise ValueError(f"Unsupported {name} hotkey. Choose a key from the list.")
        hotkeys[name] = key
    if hotkey_code(hotkeys["toggle"]) == hotkey_code(hotkeys["quit"]):
        raise ValueError("Toggle and quit hotkeys must be different keys.")
    result["hotkeys"] = hotkeys
    return result
