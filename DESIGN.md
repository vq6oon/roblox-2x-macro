---
name: Boost Macro
description: Material Design 3 native desktop controller.
colors:
  primary-light: "#775a19"
  primary-dark: "#edc16b"
  on-primary-light: "#ffffff"
  on-primary-dark: "#402d00"
  primary-container-light: "#f5dfae"
  primary-container-dark: "#44351b"
  surface-light: "#fff8f1"
  surface-dark: "#17130e"
  container-light: "#f5ece0"
  container-dark: "#211d17"
  high-light: "#eee4d7"
  high-dark: "#2c271f"
  text-light: "#241a0d"
  text-dark: "#eee1cf"
  muted-light: "#625746"
  muted-dark: "#d1c4b0"
  outline-light: "#d3c5b1"
  outline-dark: "#514738"
  error-light: "#9e2526"
  error-dark: "#ffb4ab"
  error-container-light: "#ffdad6"
  error-container-dark: "#522523"
  success-light: "#405c29"
  success-dark: "#bbd1a0"
  icon-container: "#f4dcac"
  icon-foreground: "#604515"
typography:
  body: { fontFamily: "Roboto", fontSize: "14px", fontWeight: 400 }
  helper: { fontFamily: "Roboto", fontSize: "13px", fontWeight: 400 }
  caption: { fontFamily: "Roboto", fontSize: "12px", fontWeight: 400 }
  app-title: { fontFamily: "Roboto", fontSize: "24px", fontWeight: 500 }
  status: { fontFamily: "Roboto", fontSize: "26px", fontWeight: 500 }
  status-compact: { fontFamily: "Roboto", fontSize: "23px", fontWeight: 500 }
  metric: { fontFamily: "Roboto", fontSize: "28px", fontWeight: 500 }
  section: { fontFamily: "Roboto", fontSize: "18px", fontWeight: 500 }
  diagnostics-title: { fontFamily: "Roboto", fontSize: "20px", fontWeight: 500 }
  diagnostic-row: { fontFamily: "Roboto", fontSize: "16px", fontWeight: 500 }
rounded:
  notice: "16px"
  activity: "20px"
  run-panel: "28px"
spacing:
  title-gap: "3px"
  field-gap: "4px"
  helper-gap: "6px"
  subsection-offset: "8px"
  inline-gap: "10px"
  grid-row: "12px"
  header-gap: "14px"
  section-gap: "16px"
  log-inset: "18px"
  panel-inset: "20px"
  grid-column: "24px"
  window-wide: "28px"
components:
  filled-action-light: { backgroundColor: "{colors.primary-light}", textColor: "{colors.on-primary-light}" }
  filled-action-dark: { backgroundColor: "{colors.primary-dark}", textColor: "{colors.on-primary-dark}" }
---

# Design System: Boost Macro

## Overview
**Creative North Star: "Native Material 3 desktop control"**

This is an Operate-mode Linux desktop interface, implemented with PySide6 and Qt Quick Controls Material. Run state and safety actions take priority over decoration.

Preserve the native controls and wallpaper-derived tonal hierarchy, with amber as the fallback. Do not translate the application into a web dashboard or a mobile layout.

**Key Characteristics:**
- Persistent run controls and hotkey footer.
- One wallpaper-derived primary with semantic status colors; built-in amber without a valid desktop palette.
- Scrollable page content and native interaction states.

Source of truth: `gui/*.qml`, `gui_app.py`, `gui_theme.py`, `gui_palette.py`, and `gui/icons/*.svg`. Captures in `.impeccable/review/` are local review evidence, not application assets.

## Colors
Use the paired light/dark roles; there is no separate secondary or tertiary accent. The frontmatter's hex values document the built-in amber fallback, not a fixed runtime palette.

- **Primary / on-primary:** filled actions, the selected theme segment, icon contrast, and the Material accent. **Primary-container:** the active run panel.
- **Surface / container / high:** window and tabs / idle run panel, activity well, and theme-picker track / Stop and non-error notice backgrounds.
- **Text / muted:** primary content / supporting labels and guidance. **Outline:** authored one-pixel separators; native field outlines remain Qt-owned.
- **Error / error-container:** warnings, failed diagnostics, and error notices. **Success:** the diagnostics “Ready” label; never substitute it for the active run-panel tone.
- **Icon-container / icon-foreground:** fixed two-color boost SVG in both themes. Action SVGs are recolored by their controls.

`gui_palette.py` reads `$XDG_STATE_HOME/quickshell/user/generated/colors.json` (default `~/.local/state/`). Keep readable desktop roles for the mode they describe; generate the opposite mode with Material HCT / Tonal Spot (2021 specification). Small supporting/error text receives contrast corrections where needed. Missing or malformed data starts with amber or retains the last-good palette. Debounced file/directory watches handle in-place writes, atomic replacement, deletion/recreation, and a palette created after launch. Never write to the desktop palette.

The picker keeps System, Light, and Dark as appearance choices independent of wallpaper hue. System observes the freedesktop appearance portal's `color-scheme` preference and live signals, falling back to native Qt hints when unspecified/unavailable. Light/Dark explicitly select `Material.Light`/`Material.Dark`. The choice persists in `QSettings("roblox-2x-macro", "BoostMacro")` under `appearance`, separately from macro configuration.

`ThemePalette.qml` interpolates each color role over **220ms with `Easing.OutCubic`**, including live wallpaper changes and interrupted reversals. Its internal `primaryInk` property exposes the `onPrimary` role to the view. With interface animations disabled, role changes apply immediately.

## Typography
Roboto is the workhorse, not a display treatment. It is requested by the application and QML, not bundled; Qt resolves an available system fallback if it is missing. All documented sizes and layout measurements are Qt logical pixels.

Use `app-title` for the header, `status` / `status-compact` for run state, `metric` for session values, and `section` for activity/settings headings. Diagnostics uses its two named heading roles. Body, helper, and caption roles cover controls, explanatory text/logs, and footer/safety metadata respectively. Diagnostic outcome labels additionally use medium weight at the helper size.

Retain Qt's default line metrics and tracking. The activity empty message alone explicitly uses proportional line height `1.5`; there is no authored monospace or global tracking scale.

## Layout
- Default window: **1000 × 820**; minimum: **640 × 680**. This is a desktop minimum, not a mobile breakpoint.
- At **window width < 800**, use the panel-inset token for outer margins, compact status type, and an **icon-only 132px** theme picker. Otherwise use window-wide margins and the **268px** labeled picker. The header remains a row; its subtitle elides.
- The persistent run grid remains **two-column at every supported width**, including 640px: status/safety left, actions/dry-run right. Overview metrics also remain a three-item row.
- Only the detection/timing settings grid changes to **two columns when `SettingsPage.width < 700`**, otherwise three. This threshold measures the page, not the window; the anchor-coordinate row stays three-column.
- Keep header, optional notice, run panel, tabs, and hotkey footer outside page scrolling. The shrinking page stack has zero minimum height; Overview, Settings, and Diagnostics scroll vertically with horizontal scrolling suppressed. Preserve room for the footer and error notice. The activity list has its own vertical scrolling.
- Use section-gap between major blocks, panel-inset inside the run panel, grid-row / grid-column for its grid, and log-inset / inline-gap for activity padding/rows. Number-field labels use field-gap. Keep the existing local gaps rather than imposing a new spacing scale.

## Elevation & Depth
Authored panels use flat tonal fills: no custom shadows or gradients. A short, bounded blur belongs only to tab-page arrival; there is no idle or whole-window blur. Qt Material owns control elevation and pressed feedback; there is no project-defined numeric shadow token. `SoftwareSurface.qml` disables unsupported native elevation layers only in the software renderer so filled actions and dropdown popup surfaces remain visible; their native content and ripple remain intact.

## Motion
- **Focal moment:** the arriving tab page, not the persistent controls. Use a **240ms `Easing.OutExpo`** reveal: opacity **0.45 → 1**, horizontal translation **±10 → 0px**, and bounded blur **0.45 → 0** (`blurMax: 12`). Direction follows the tab index. Clip to the page viewport and permit repeated/interrupted navigation.
- Allocate the page's `MultiEffect` layer only while arrival is running on hardware graphics. Software uses the same fade/slide without blur. Release the layer when settled; do not add continuous effects.
- Keep Start/Pause/Resume, Stop, safety guidance, and footer stationary and responsive. Preserve native ripple, hover, focus, disabled states, and the Qt tab indicator; do not add hover scaling or delayed activation.
- **Settings → Interface animations** persists under the QSettings key `animationsEnabled`. Turning it off, including mid-transition, settles authored page motion immediately and disables authored color transitions. Native Material feedback remains. Hidden windows also settle page arrival.
- The theme picker's selected segment fill fades over **180ms with `Easing.OutCubic`** and applies immediately when interface animations are off. Hover feedback follows the same preference.

## Shapes
Use run-panel corners for the status surface, activity corners for the log well, and notice corners for notices. The 48px boost SVG has 16px corners. Filled actions and Stop use `Material.FullScale` rounding, not a hand-drawn radius. Keep outlined-field and other control shapes native. The theme picker is a fully rounded 48px tonal track with 4px inset and 40px pill segments. Authored separators are one logical pixel high.

## Components
- **Run panel:** status, detail, safety text, actions, and dry-run stay together. Switch from container to primary-container only while `bridge.active`; animate that color over **180ms with `Easing.OutExpo`** when interface animations are enabled. The state and counts come from the bridge, never simulated telemetry.
- **Actions:** Start/Pause/Resume uses the filled-action colors and a **158 × 52px layout allocation**; Stop uses high/text and a 52px allocation. Qt's native insets determine the painted button height. Save settings and Run checks reuse filled colors; secondary utilities are flat buttons. Preserve all existing enabled/busy bindings.
- **Inputs:** `NumberField` pairs a wrapping, unit-bearing label with a mouse-selectable `Material.Outlined` text field and `IntValidator`. Game-window fields are outlined too. Do not invent per-field error decoration; the existing notice communicates configuration failures.
- **Theme picker:** `ThemePicker` is a three-segment tonal pill for System, Light, and Dark. Each segment is a 40px-tall `Button` with a paired icon and label at regular width, icon-only at compact width with a tooltip. The selected segment uses primary/on-primary; unselected icons use text on the container track. Preserve native Material ripple, keyboard focus, arrow-key focus movement, and checked radio semantics. It replaces the old header `ComboBox` so appearance reads as a mode switch, not a form field.
- **Navigation and states:** retain Qt `TabBar`, `ComboBox`, `Switch`, `Button`, and `TextField` behavior, including selected-tab indicator, ripple/pressed/hover feedback, keyboard focus, and disabled treatment. These states are style-owned, not custom opacity or browser-CSS tokens.
- **Activity and diagnostics:** wrap plain-text backend output; keep the activity empty message and scroll-to-end behavior. Diagnostics uses textual Ready/Needs attention labels plus semantic color and an indeterminate progress bar only while checking. Notices wrap, expose an accessible alert role, and retain Dismiss.
- **Assets:** all authored UI assets are SVGs in `gui/icons/` (boost, play, pause, stop, theme-system, theme-light, theme-dark). The decorative header image and picker glyphs are ignored by accessibility where their controls carry names; labeled action icons remain part of their native controls.

## Do's and Don'ts
### Do:
- **Do** use paired light/dark role tokens and portal-backed System appearance with native Qt fallback.
- **Do** preserve the two-column run panel and scroll the page area.
- **Do** retain native Material ripple, keyboard focus, disabled, and outlined-field behavior.

### Don't:
- **Don't** add decorative charts, invented activity, imagery, or performance claims.
- **Don't** replace native control states with browser CSS or a mobile layout.
- **Don't** introduce raster UI assets; keep authored icons as SVG.
