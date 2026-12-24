---
version: 1
slug: "gui-main-qml"
primary_target: "gui/Main.qml"
related_targets: []
---

# Desktop macro controller

Mode: Operate. Build path: code-first, native Qt Quick desktop.
Audience: the existing Sober/Hyprland user. Task: safely control and configure
the existing boost macro without a terminal. Preserve the CLI and detector.

## Direction contract

**THESIS:** A Material Design 3 desktop controller whose run state and stop
action stay visible, rather than a decorative gaming dashboard.

**OWN-WORLD:** Wallpaper-derived Material roles with an amber fallback, tonal surfaces, fully rounded
actions, outlined fields, a restrained sans-serif scale, native Qt Material
focus/ripple states. Follow the system theme with explicit light/dark overrides.
Follow Quickshell palette changes live without changing the desktop. Use one
bounded, interruptible tab arrival (fade, directional slide, temporary blur),
role-color transitions, and a persisted reduced-motion option. Run and Stop stay immediate.

**STORY:** See that the macro is idle; optionally select dry-run; start;
focus Sober; read live status and click counts; pause or stop. Stop to edit
settings or run diagnostics. Save without discarding detector configuration.

**FIRST VIEWPORT:** A compact top app bar with a segmented System/Light/Dark
appearance pill (labels at regular width, icon-only at compact), persistent run
panel with start/pause and stop, then tabs for Overview, Settings, and Diagnostics. Overview shows
session counts, focus-safety guidance, and a chronological activity log.
At smaller desktop widths, content stacks and scrolls; controls remain reachable.
The signature interaction is a tonal status surface changing with the actual
worker state, never a simulated preview or fabricated telemetry.

**FORM:** seed: none (pinned). User: "guinya mau md3", "Desktop (Recommended)",
"Lengkap (Recommended)"; the approved full controller scope fixes the first
surface as start/pause, status, counters, dry-run, settings, log, diagnostics.

**FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance".
