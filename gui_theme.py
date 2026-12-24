"""Observe the desktop color scheme, including non-KDE Wayland sessions."""
from __future__ import annotations

from PySide6.QtCore import SLOT, Property, QObject, Qt, Signal, Slot
from PySide6.QtDBus import (
    QDBusConnection,
    QDBusMessage,
    QDBusPendingCallWatcher,
    QDBusServiceWatcher,
    QDBusVariant,
)
from PySide6.QtGui import QGuiApplication

PORTAL_SERVICE = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
SETTINGS_INTERFACE = "org.freedesktop.portal.Settings"
APPEARANCE_NAMESPACE = "org.freedesktop.appearance"


class SystemTheme(QObject):
    """Prefer the standard appearance portal; retain native Qt as a fallback."""

    changed = Signal()

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._portal_scheme: int | None = None
        self._revision = 0
        self._hints = QGuiApplication.styleHints()
        self._hints.colorSchemeChanged.connect(self.changed.emit)
        self._bus = QDBusConnection.sessionBus()
        self._bus.connect(
            PORTAL_SERVICE, PORTAL_PATH, SETTINGS_INTERFACE, "SettingChanged",
            self, SLOT("_setting_changed(QString,QString,QDBusVariant)"),
        )
        self._service = QDBusServiceWatcher(
            PORTAL_SERVICE, self._bus,
            QDBusServiceWatcher.WatchModeFlag.WatchForOwnerChange, self,
        )
        self._service.serviceOwnerChanged.connect(self._owner_changed)
        self._read_portal()

    @Property(bool, notify=changed)
    def dark(self) -> bool:
        if self._portal_scheme in (1, 2):
            return self._portal_scheme == 1
        return self._hints.colorScheme() == Qt.ColorScheme.Dark

    def _set_scheme(self, value) -> None:
        # Settings.Read may contain nested variants; SettingChanged contains one.
        while isinstance(value, QDBusVariant):
            value = value.variant()
        scheme = value if type(value) is int and value in (1, 2) else None
        if scheme != self._portal_scheme:
            self._portal_scheme = scheme
            self.changed.emit()

    def _read_portal(self) -> None:
        message = QDBusMessage.createMethodCall(
            PORTAL_SERVICE, PORTAL_PATH, SETTINGS_INTERFACE, "Read",
        )
        message.setArguments([APPEARANCE_NAMESPACE, "color-scheme"])
        revision = self._revision
        watcher = QDBusPendingCallWatcher(self._bus.asyncCall(message, 1500), self)
        watcher.finished.connect(lambda call: self._read_finished(call, revision))

    def _read_finished(self, watcher: QDBusPendingCallWatcher, revision: int) -> None:
        reply = watcher.reply()
        if revision == self._revision and reply.type() == QDBusMessage.MessageType.ReplyMessage:
            arguments = reply.arguments()
            if arguments:
                self._set_scheme(arguments[0])
        watcher.deleteLater()

    @Slot(str, str, QDBusVariant)
    def _setting_changed(self, namespace: str, key: str, value: QDBusVariant) -> None:
        if namespace == APPEARANCE_NAMESPACE and key == "color-scheme":
            self._revision += 1
            self._set_scheme(value)

    @Slot(str, str, str)
    def _owner_changed(self, _service: str, _old_owner: str, new_owner: str) -> None:
        self._revision += 1
        if new_owner:
            self._read_portal()
        else:
            self._set_scheme(None)
