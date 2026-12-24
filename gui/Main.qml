import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Effects
import QtQuick.Layouts

ApplicationWindow {
    id: window
    objectName: "mainWindow"
    visible: true
    width: 1000
    height: 820
    minimumWidth: 640
    minimumHeight: 680
    title: "Boost Macro · Throw for Baddies"
    font.family: "Roboto"
    font.pixelSize: 14

    Material.theme: bridge.appearance === "dark" ? Material.Dark
                    : bridge.appearance === "light" ? Material.Light
                    : bridge.systemDark ? Material.Dark : Material.Light
    Material.accent: colors.primary
    Material.primary: colors.primary
    Material.foreground: colors.text
    Material.background: colors.surface
    color: colors.surface

    readonly property bool compact: width < 800
    readonly property bool motionEnabled: bridge.animationsEnabled && visible
    ThemePalette {
        id: palette
        schemes: bridge.themePalettes
        dark: window.Material.theme === Material.Dark
        animate: window.motionEnabled
    }
    readonly property var colors: ({
        dark: palette.dark,
        surface: palette.surface,
        container: palette.container,
        high: palette.high,
        text: palette.text,
        muted: palette.muted,
        primary: palette.primary,
        onPrimary: palette.primaryInk,
        primaryContainer: palette.primaryContainer,
        outline: palette.outline,
        error: palette.error,
        errorContainer: palette.errorContainer,
        success: palette.success
    })

    onClosing: function(close) {
        if (bridge.running || bridge.diagnosing) {
            close.accepted = false
            bridge.requestClose()
        } else {
            bridge.shutdown()
        }
    }

    Shortcut {
        sequences: [StandardKey.Quit]
        onActivated: bridge.requestClose()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: window.compact ? 20 : 28
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            spacing: 14
            Image {
                source: "icons/boost.svg"
                sourceSize.width: 48
                sourceSize.height: 48
                Layout.preferredWidth: 48
                Layout.preferredHeight: 48
                Accessible.ignored: true
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Label { text: "Boost macro"; font.pixelSize: 24; font.weight: Font.Medium }
                Label {
                    text: "Throw for Baddies · Sober / Wayland"
                    color: window.colors.muted
                    font.pixelSize: 13
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
            }
            ThemePicker {
                id: themePicker
                objectName: "themePicker"
                Layout.alignment: Qt.AlignVCenter
                colors: window.colors
                currentValue: bridge.appearance
                compact: window.compact
                motionEnabled: window.motionEnabled
                onSelected: function(value) { bridge.setAppearance(value) }
            }
        }

        Rectangle {
            visible: bridge.notice.length > 0
            Layout.fillWidth: true
            implicitHeight: noticeRow.implicitHeight + 20
            radius: 16
            color: bridge.noticeError ? window.colors.errorContainer : window.colors.high
            RowLayout {
                id: noticeRow
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 10
                anchors.topMargin: 10
                anchors.bottomMargin: 10
                Label {
                    text: bridge.notice
                    textFormat: Text.PlainText
                    color: bridge.noticeError ? window.colors.error : window.colors.text
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    Accessible.role: Accessible.AlertMessage
                }
                Button {
                    text: "Dismiss"
                    flat: true
                    Material.foreground: bridge.noticeError ? window.colors.error : window.colors.primary
                    onClicked: bridge.dismissNotice()
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: runLayout.implicitHeight + 40
            radius: 28
            color: bridge.active ? window.colors.primaryContainer : window.colors.container
            Behavior on color {
                enabled: window.motionEnabled
                ColorAnimation { duration: 180; easing.type: Easing.OutExpo }
            }

            GridLayout {
                id: runLayout
                anchors.fill: parent
                anchors.margins: 20
                columns: 2
                rowSpacing: 12
                columnSpacing: 24

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Label {
                        objectName: "statusLabel"
                        text: bridge.closing ? "Closing safely" : bridge.status
                        font.pixelSize: window.compact ? 23 : 26
                        font.weight: Font.Medium
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        Accessible.role: Accessible.StaticText
                    }
                    Label {
                        text: bridge.closing ? "Waiting for background work to finish…" : bridge.detail
                        textFormat: Text.PlainText
                        color: window.colors.muted
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        font.pixelSize: 13
                        maximumLineCount: 3
                        elide: Text.ElideRight
                    }
                }

                RowLayout {
                    Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
                    spacing: 10
                    Button {
                        id: startButton
                        objectName: "startButton"
                        text: !bridge.running ? "Start macro" : bridge.active ? "Pause" : "Resume"
                        icon.source: bridge.active ? "icons/pause.svg" : "icons/play.svg"
                        icon.color: window.colors.onPrimary
                        Material.background: window.colors.primary
                        Material.foreground: window.colors.onPrimary
                        Material.roundedScale: Material.FullScale
                        Layout.preferredHeight: 52
                        Layout.preferredWidth: 158
                        enabled: bridge.configValid && !bridge.stopping && !bridge.diagnosing && !bridge.closing
                        onClicked: bridge.toggle()
                        SoftwareSurface { surface: startButton.background }
                    }
                    Button {
                        id: stopButton
                        objectName: "stopButton"
                        text: "Stop"
                        icon.source: "icons/stop.svg"
                        icon.color: window.colors.text
                        Material.background: window.colors.high
                        Material.roundedScale: Material.FullScale
                        Layout.preferredHeight: 52
                        enabled: bridge.running && !bridge.stopping && !bridge.closing
                        onClicked: bridge.stop()
                        SoftwareSurface { surface: stopButton.background }
                    }
                }

                Label {
                    text: bridge.dryRun ? "DRY RUN · detection only, no mouse input"
                        : bridge.settings.require_game_focus ? "FOCUS GUARD ON · switch to your game after starting"
                        : "FOCUS GUARD OFF · clicks can reach other windows"
                    font.pixelSize: 12
                    color: !bridge.settings.require_game_focus && !bridge.dryRun
                        ? window.colors.error : window.colors.muted
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
                Switch {
                    objectName: "dryRunSwitch"
                    text: "Dry-run"
                    checked: bridge.dryRun
                    enabled: !bridge.busy
                    Layout.alignment: Qt.AlignRight
                    onToggled: bridge.setDryRun(checked)
                    ToolTip.visible: hovered
                    ToolTip.text: "Detect boosts without creating a pointer or clicking."
                }
            }
        }

        TabBar {
            id: tabs
            objectName: "mainTabs"
            Layout.fillWidth: true
            Material.background: window.colors.surface
            TabButton { text: "Overview" }
            TabButton { text: "Settings" }
            TabButton { text: "Diagnostics" }
        }

        Item {
            id: pageViewport
            objectName: "pageViewport"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            clip: true
            property real reveal: 1
            property int direction: 1
            property int previousIndex: 0
            property bool ready: false
            readonly property bool hardwareEffects: GraphicsInfo.api !== GraphicsInfo.Software
            Component.onCompleted: ready = true

            StackLayout {
                id: pages
                objectName: "pageStack"
                anchors.fill: parent
                currentIndex: tabs.currentIndex
                opacity: 0.45 + 0.55 * pageViewport.reveal
                transform: Translate { x: 10 * pageViewport.direction * (1 - pageViewport.reveal) }
                // Allocate a blur layer only for the short arrival, never while idle.
                layer.enabled: pageArrival.running && window.motionEnabled && pageViewport.hardwareEffects
                layer.effect: MultiEffect {
                    blurEnabled: true
                    blurMax: 12
                    blur: 0.45 * (1 - pageViewport.reveal)
                    autoPaddingEnabled: false
                }
                onCurrentIndexChanged: {
                    pageViewport.direction = currentIndex >= pageViewport.previousIndex ? 1 : -1
                    pageViewport.previousIndex = currentIndex
                    if (pageViewport.ready && window.motionEnabled)
                        pageArrival.restart()
                }
                OverviewPage { colors: window.colors }
                SettingsPage { colors: window.colors }
                DiagnosticsPage { colors: window.colors }
            }
            NumberAnimation {
                id: pageArrival
                target: pageViewport
                property: "reveal"
                from: 0
                to: 1
                duration: 240
                easing.type: Easing.OutExpo
            }
            Connections {
                target: window
                function onMotionEnabledChanged() {
                    if (!window.motionEnabled) {
                        pageArrival.stop()
                        pageViewport.reveal = 1
                    }
                }
            }
        }

        Label {
            text: "Global hotkeys in game: " + String(bridge.settings.toggle_key).toUpperCase()
                + " toggle · " + String(bridge.settings.quit_key).toUpperCase() + " quit"
            color: window.colors.muted
            font.pixelSize: 12
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
    }
}
