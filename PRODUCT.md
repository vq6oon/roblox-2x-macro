# Product

<!-- impeccable:product-schema 1 -->

## Platform

Linux desktop, using Qt Quick; the existing Python CLI remains supported.

## Users and purpose

Players of Throw for Baddies running Roblox in Sober on Hyprland/Wayland.
The macro identifies the amber boost disc from screen pixels and clicks it.
It does not inspect game memory or modify game files.

## Confirmed GUI scope

The user requested a new branch with a desktop Material Design 3 interface
and approved start/pause controls, live status, click counts, dry-run mode,
main configuration editing, an activity log, and backend diagnostics.
The existing CLI, global hotkeys, focus guard, calibrated detector, and
click targeting must remain available.

Appearance follows the desktop light/dark preference and Quickshell wallpaper
colors live, with explicit Light/Dark overrides and a built-in amber fallback.
Short transitions provide continuity without delaying run/stop actions; an
interface-animation preference provides reduced motion. The default toggle is
F6 (F8 quits). A per-user desktop entry makes the GUI searchable with Super
without modifying Hyprland keybindings.

## Operating constraints

- Capture uses grim; window queries use hyprctl.
- Real clicks require access to /dev/uinput; global hotkeys require readable
  keyboard devices. No permission changes happen automatically.
- Opening the GUI must not start clicking. Dry-run never creates a pointer.
- Configuration remains in config.json (or an explicitly selected file).
- Detector thresholds and additional JSON keys must survive GUI edits.
- No usage claims, game results, or benchmark values are invented.

## Evidence

README.md documents the current behavior. tests/test_linux_port.py and its
real screenshot fixtures cover detection and click targeting.

## Brand commitment

Material Design 3 is explicitly requested. No existing visual interface or
brand assets constrain the new desktop surface.
