import QtQuick

QtObject {
    id: palette
    required property var schemes
    required property bool dark
    required property bool animate
    readonly property var roles: schemes[dark ? "dark" : "light"]
    property color surface: roles.surface
    property color container: roles.container
    property color high: roles.high
    property color text: roles.text
    property color muted: roles.muted
    property color primary: roles.primary
    property color primaryInk: roles.onPrimary
    property color primaryContainer: roles.primaryContainer
    property color outline: roles.outline
    property color error: roles.error
    property color errorContainer: roles.errorContainer
    property color success: roles.success
    Behavior on surface { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on container { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on high { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on text { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on muted { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on primary { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on primaryInk { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on primaryContainer { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on outline { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on error { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on errorContainer { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on success { enabled: palette.animate; ColorAnimation { duration: 220; easing.type: Easing.OutCubic } }
}
