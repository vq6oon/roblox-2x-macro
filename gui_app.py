"""Optional Qt Quick / Material Design 3 desktop entry point."""
from __future__ import annotations

import argparse
import glob
import os
import signal
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

try:
    from PySide6.QtCore import (
        Property,
        QObject,
        QSettings,
        Qt,
        QThread,
        QTimer,
        QUrl,
        Signal,
        Slot,
    )
    from PySide6.QtGui import QFont, QGuiApplication, QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
except ImportError as exc:
    raise SystemExit(
        "GUI dependencies are missing. Run ./run_gui.sh, or install requirements-gui.txt "
        "with the same Python interpreter."
    ) from exc

import macro
import wayland_capture as cap
from gui_config import form_values, merge_settings
from gui_palette import DesktopPalette
from gui_theme import SystemTheme

BASE_DIR = Path(__file__).resolve().parent


class BackgroundTask(QThread):
    """Keep blocking compositor and detection work off the Qt UI thread."""

    def __init__(self, job: Callable, parent: QObject) -> None:
        super().__init__(parent)
        self.job = job
        self.result = None
        self.error = ""

    def run(self) -> None:
        try:
            self.result = self.job()
        except Exception as exc:  # noqa: BLE001 - isolate worker failures at the UI boundary
            self.error = f"{type(exc).__name__}: {exc}"


def collect_diagnostics(config: dict) -> list[dict]:
    """Read-only checks: never create a pointer, move it, or send clicks."""
    rows = []

    def check(name: str, probe: Callable) -> None:
        try:
            ok, detail = probe()
            rows.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        except Exception as exc:  # noqa: BLE001 - one failed backend must not hide other checks
            rows.append({"name": name, "ok": False, "detail": str(exc)})

    def session():
        outputs = cap.list_outputs()
        return bool(outputs), (
            ", ".join(f"{o.name} · {o.width} × {o.height}" for o in outputs)
            or "No Hyprland outputs found. Run inside your Hyprland session; check hyprctl."
        )

    def capture():
        rgb = cap.grab_rgb()
        return rgb is not None, (
            f"grim captured {rgb.shape[1]} × {rgb.shape[0]} pixels."
            if rgb is not None else "grim returned no frame. Check grim and WAYLAND_DISPLAY."
        )

    def game():
        target = config.get("target_window_class", "org.vinegarhq.Sober")
        found = cap.find_window_class(target)
        return bool(found), (
            f"Found {target}." if found else f"Open Sober/Roblox. No window matching {target}."
        )

    def input_device():
        ok = os.path.exists("/dev/uinput") and os.access("/dev/uinput", os.W_OK)
        return ok, (
            "/dev/uinput is writable. Permissions only; no input was sent."
            if ok else "No write access to /dev/uinput. See README → Requirements."
        )

    def keyboard():
        readable = any(os.access(p, os.R_OK) for p in glob.glob("/dev/input/event*"))
        return readable, (
            "Input events are readable; the hotkey listener checks keyboard capabilities."
            if readable else "No readable input events. Check input group membership, then re-login."
        )

    for name, probe in (("Hyprland session", session), ("Screen capture", capture),
                        ("Game window", game), ("Click permissions", input_device),
                        ("Global hotkeys", keyboard)):
        check(name, probe)
    return rows


class MacroBridge(QObject):
    changed = Signal()
    settingsChanged = Signal()
    logsChanged = Signal()
    diagnosticsChanged = Signal()
    paletteChanged = Signal()
    closeReady = Signal()
    runtimeEvent = Signal(object)
    toggleRequested = Signal()
    quitRequested = Signal()

    def __init__(self, config_path: Path, dry_run: bool = False) -> None:
        super().__init__()
        self._path = config_path.resolve()
        self._config = {}
        self._draft = form_values({})
        self._valid = False
        self._dirty = False
        self._worker: BackgroundTask | None = None
        self._diagnostic_worker: BackgroundTask | None = None
        self._listener: macro.HotkeyListener | None = None
        self._control: macro.MacroControl | None = None
        self._dry_run = dry_run
        self._stopping = False
        self._closing = False
        self._status = "Ready to start"
        self._detail = "The macro is off. Start when your game is ready."
        self._resume_status = (self._status, self._detail)
        self._clicks = 0
        self._detections = 0
        self._started = 0.0
        self._elapsed = 0.0
        self._notice = ""
        self._notice_error = False
        self._logs: list[str] = []
        self._diagnostics: list[dict] = []
        self._preferences = QSettings("roblox-2x-macro", "BoostMacro")
        self._appearance = str(self._preferences.value("appearance", "system"))
        if self._appearance not in ("system", "light", "dark"):
            self._appearance = "system"
        self._animations_enabled = self._preferences.value("animationsEnabled", True, type=bool)
        self._system_theme = SystemTheme(self)
        self._system_theme.changed.connect(self.changed.emit)
        self._desktop_palette = DesktopPalette(self)
        self._desktop_palette.changed.connect(self.paletteChanged.emit)
        self.runtimeEvent.connect(self._receive_event)
        self.toggleRequested.connect(self._hotkey_toggle)
        self.quitRequested.connect(self.requestClose)
        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self.changed.emit)
        self._load()
        if self._valid:
            self._restart_hotkeys()

    @Property(bool, notify=changed)
    def running(self) -> bool:
        return self._worker is not None

    @Property(bool, notify=changed)
    def active(self) -> bool:
        return bool(self.running and self._control and self._control.active)

    @Property(bool, notify=changed)
    def stopping(self) -> bool:
        return self._stopping

    @Property(bool, notify=changed)
    def closing(self) -> bool:
        return self._closing

    @Property(bool, notify=changed)
    def diagnosing(self) -> bool:
        return self._diagnostic_worker is not None

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self.running or self.diagnosing or self._closing

    @Property(bool, notify=changed)
    def configValid(self) -> bool:
        return self._valid

    @Property(bool, notify=changed)
    def dirty(self) -> bool:
        return self._dirty

    @Property(str, constant=True)
    def configPath(self) -> str:
        return str(self._path)

    @Property("QVariantMap", notify=settingsChanged)
    def settings(self) -> dict:
        return self._draft

    @Property("QStringList", constant=True)
    def hotkeyOptions(self) -> list[str]:
        return [key for key in macro.KEYCODES if key != "escape"]

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status

    @Property(str, notify=changed)
    def detail(self) -> str:
        return self._detail

    @Property(int, notify=changed)
    def clickCount(self) -> int:
        return self._clicks

    @Property(int, notify=changed)
    def detectionCount(self) -> int:
        return self._detections

    @Property(str, notify=changed)
    def uptime(self) -> str:
        elapsed = time.monotonic() - self._started if self.running else self._elapsed
        seconds = max(0, int(elapsed))
        return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"

    @Property(bool, notify=changed)
    def dryRun(self) -> bool:
        return self._dry_run

    @Property(str, notify=changed)
    def appearance(self) -> str:
        return self._appearance

    @Property(bool, notify=changed)
    def systemDark(self) -> bool:
        return self._system_theme.dark

    @Property(bool, notify=changed)
    def animationsEnabled(self) -> bool:
        return self._animations_enabled

    @Property("QVariantMap", notify=paletteChanged)
    def themePalettes(self) -> dict:
        return self._desktop_palette.palettes

    @Property(str, notify=paletteChanged)
    def paletteSource(self) -> str:
        return self._desktop_palette.source

    @Property(str, notify=changed)
    def notice(self) -> str:
        return self._notice

    @Property(bool, notify=changed)
    def noticeError(self) -> bool:
        return self._notice_error

    @Property("QStringList", notify=logsChanged)
    def logs(self) -> list[str]:
        return self._logs

    @Property("QVariantList", notify=diagnosticsChanged)
    def diagnostics(self) -> list[dict]:
        return self._diagnostics

    def _log(self, text: str) -> None:
        self._logs.append(f"{datetime.now():%H:%M:%S}  {text}")
        self._logs = self._logs[-200:]
        self.logsChanged.emit()

    def _notify(self, text: str, error: bool = False) -> None:
        self._notice, self._notice_error = text, error
        self.changed.emit()

    def _load(self) -> None:
        try:
            config = macro.load_config(self._path)
            if not isinstance(config, dict):
                raise TypeError("Configuration must be a JSON object.")
            draft = form_values(config)
            # Validate without rewriting calibrated or advanced configuration.
            merge_settings(config, draft)
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            self._valid = False
            self._notify(f"Cannot load {self._path}: {exc} Fix the file and choose Reload.", True)
            return
        self._config, self._draft = config, draft
        self._valid, self._dirty = True, False
        self.settingsChanged.emit()
        self.changed.emit()

    def _restart_hotkeys(self) -> None:
        self._stop_hotkeys()
        if self._closing:
            return
        hotkeys = self._config.get("hotkeys", {}) or {}
        self._listener = macro.HotkeyListener(
            hotkeys.get("toggle", "f6"), hotkeys.get("quit", "f8"),
            self.toggleRequested.emit, self.quitRequested.emit,
        )
        self._listener.start()
        QTimer.singleShot(500, self._hotkey_warnings)

    def _stop_hotkeys(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener.join(timeout=1)
            self._listener = None

    def _hotkey_warnings(self) -> None:
        if self._listener is not None:
            for warning in self._listener.warnings:
                self._log(f"Hotkeys: {warning}")
                self._notify("Global hotkeys unavailable. Use the buttons; see Diagnostics.", True)

    @Slot()
    def _hotkey_toggle(self) -> None:
        # Typing into settings must never arm the macro accidentally.
        if QGuiApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
            self.toggle()
            macro.winput.beep("on" if self.active else "off", self._config.get("beep_feedback", True))

    @Slot(str, "QVariant")
    def setSetting(self, key: str, value) -> None:
        if self.busy or key not in self._draft:
            return
        self._draft[key] = value
        self._dirty = self._draft != form_values(self._config)
        self.changed.emit()

    @Slot(bool)
    def setDryRun(self, value: bool) -> None:
        if not self.busy:
            self._dry_run = value
            self.changed.emit()

    @Slot(str)
    def setAppearance(self, value: str) -> None:
        if value in ("system", "light", "dark"):
            self._appearance = value
            self._preferences.setValue("appearance", value)
            self.changed.emit()

    @Slot(bool)
    def setAnimationsEnabled(self, value: bool) -> None:
        self._animations_enabled = value
        self._preferences.setValue("animationsEnabled", value)
        self.changed.emit()

    @Slot()
    def dismissNotice(self) -> None:
        self._notify("")

    @Slot(result=bool)
    def saveSettings(self) -> bool:
        if self.busy or not self._valid:
            return False
        try:
            # Merge into the current file so unrelated externally added keys survive.
            current = macro.load_config(self._path)
            updated = merge_settings(current, self._draft)
            macro.save_config(self._path, updated)
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            self._notify(f"Settings not saved: {exc}", True)
            return False
        old_keys = self._config.get("hotkeys")
        self._config, self._draft = updated, form_values(updated)
        self._dirty = False
        self.settingsChanged.emit()
        if old_keys != updated.get("hotkeys"):
            self._restart_hotkeys()
        self._notify("Settings saved.")
        return True

    @Slot()
    def reloadSettings(self) -> None:
        if not self.busy:
            self._load()
            if self._valid:
                self._restart_hotkeys()
                self._notify("Settings reloaded from disk.")

    @Slot()
    def toggle(self) -> None:
        if self._stopping or self.diagnosing or self._closing:
            return
        if self.running:
            active = self._control.toggle()
            if active:
                # The worker deduplicates unchanged statuses. A quick pause/resume
                # may be shorter than its wait, so retain its confirmed status.
                self._status, self._detail = self._resume_status
            else:
                self._resume_status = (self._status, self._detail)
                self._status = "Paused"
                self._detail = "No new clicks until you resume."
            self._log("Macro resumed." if active else "Macro paused.")
            self.changed.emit()
            return
        if not self.saveSettings():
            return
        self._notice = ""
        self._clicks, self._detections, self._elapsed = 0, 0, 0.0
        self._started = time.monotonic()
        self._control = macro.MacroControl(active=True)
        self._status, self._detail = "Starting", "Checking capture and input backends…"
        self._resume_status = (self._status, self._detail)
        config = self._config.copy()
        control = self._control
        dry_run = self._dry_run
        self._worker = BackgroundTask(lambda: macro.run_live(
            self._path, config, dry_run=dry_run, control=control,
            on_event=self.runtimeEvent.emit, listen_hotkeys=False,
        ), self)
        self._worker.finished.connect(self._run_finished)
        self._worker.start()
        self._clock.start()
        self._log("Session started · dry-run, no clicks." if dry_run else "Session started · clicks enabled.")
        self.changed.emit()

    @Slot()
    def stop(self) -> None:
        if self._control is not None and self.running:
            self._control.stop()
            self._stopping = True
            self._status = "Stopping"
            self._detail = "Waiting for the current capture or input operation to finish…"
            self.changed.emit()

    @Slot(object)
    def _receive_event(self, event: dict) -> None:
        kind = event.get("type")
        self._clicks = event.get("clicks", self._clicks)
        self._detections = event.get("detections", self._detections)
        if kind == "error":
            self._notify(event["message"], True)
            self._log(f"Error: {event['message']}")
        elif kind == "warning":
            self._log(event["message"])
        elif kind == "status" and event.get("status") != "off" and not self._stopping:
            status = event["status"]
            titles = {"searching": "Searching for boost", "wait": "Waiting for next boost",
                       "dry": "Boost detected · dry-run", "click": "Boost claimed",
                       "paused": "Waiting for game" if "focused" in event["message"] else "Capture unavailable"}
            # A queued worker acknowledgement may arrive while the UI is paused.
            self._resume_status = (
                titles.get(status, "Paused"),
                event["message"].partition("] ")[2] or event["message"],
            )
            if self.active:
                self._status, self._detail = self._resume_status
                self._log(event["message"])
        self.changed.emit()

    @Slot()
    def _run_finished(self) -> None:
        worker = self._worker
        self._elapsed = time.monotonic() - self._started
        self._clock.stop()
        self._worker, self._control = None, None
        self._stopping = False
        failed = bool(worker.error or worker.result != 0)
        self._status = "Session failed" if failed else "Stopped"
        self._detail = (
            worker.error or self._notice or "Check input permissions in Diagnostics."
            if failed else "No clicks are being sent. Settings are ready to edit."
        )
        if worker.error:
            self._notify(worker.error, True)
        self._log(f"Session {'failed' if failed else 'stopped'} · {self._clicks} clicks, {self._detections} detections.")
        worker.deleteLater()
        self.changed.emit()
        self._finish_close()

    @Slot()
    def runDiagnostics(self) -> None:
        if self.busy or not self._valid:
            return
        self._diagnostics = []
        self.diagnosticsChanged.emit()
        self._diagnostic_worker = BackgroundTask(lambda: collect_diagnostics(self._config), self)
        self._diagnostic_worker.finished.connect(self._diagnostics_finished)
        self._diagnostic_worker.start()
        self.changed.emit()

    @Slot()
    def _diagnostics_finished(self) -> None:
        worker = self._diagnostic_worker
        self._diagnostic_worker = None
        self._diagnostics = worker.result or []
        if worker.error:
            self._notify(worker.error, True)
        self._log("Read-only backend checks finished. No input was sent.")
        worker.deleteLater()
        self.diagnosticsChanged.emit()
        self.changed.emit()
        self._finish_close()

    @Slot()
    def clearLog(self) -> None:
        self._logs.clear()
        self.logsChanged.emit()

    @Slot()
    def copyLog(self) -> None:
        QGuiApplication.clipboard().setText("\n".join(self._logs))
        self._notify("Activity log copied.")

    @Slot()
    def requestClose(self) -> None:
        self._closing = True
        self._stop_hotkeys()
        self.stop()
        self.changed.emit()
        self._finish_close()

    def _finish_close(self) -> None:
        if self._closing and not self.running and not self.diagnosing:
            self.closeReady.emit()

    @Slot()
    def shutdown(self) -> None:
        self._stop_hotkeys()
        if self._control is not None:
            self._control.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Throw for Baddies · Material Design 3 desktop")
    parser.add_argument("--config", type=Path, default=macro.DEFAULT_CONFIG_PATH)
    parser.add_argument("--dry-run", action="store_true", help="select dry-run (still starts idle)")
    args = parser.parse_args()
    QQuickStyle.setStyle("Material")
    app = QGuiApplication([sys.argv[0]])
    app.setApplicationName("Boost Macro")
    app.setDesktopFileName("roblox-2x-macro")
    app.setFont(QFont("Roboto", 11))
    app.setWindowIcon(QIcon(str(BASE_DIR / "gui/icons/boost.svg")))
    bridge = MacroBridge(args.config, args.dry_run)
    bridge.closeReady.connect(app.quit)
    app.aboutToQuit.connect(bridge.shutdown)
    signal.signal(signal.SIGINT, lambda *_: bridge.requestClose())
    signal.signal(signal.SIGTERM, lambda *_: bridge.requestClose())
    engine = QQmlApplicationEngine()
    bridge.setParent(engine)
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(QUrl.fromLocalFile(str(BASE_DIR / "gui/Main.qml")))
    if not engine.rootObjects():
        bridge.shutdown()
        return 1
    # Periodically return to Python so SIGINT is handled while Qt owns the loop.
    signal_timer = QTimer()
    signal_timer.timeout.connect(lambda: None)
    signal_timer.start(250)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
