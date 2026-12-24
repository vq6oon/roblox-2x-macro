import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ScrollView {
    id: page
    required property var colors
    clip: true
    contentWidth: availableWidth
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

    ColumnLayout {
        width: page.availableWidth
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 6
                Label { text: "Backend checks"; font.pixelSize: 20; font.weight: Font.Medium }
                Label {
                    text: "Read-only checks. No pointer movement or clicks."
                    font.pixelSize: 13
                    color: page.colors.muted
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
            }
            Button {
                id: diagnosticsButton
                objectName: "runDiagnostics"
                text: bridge.diagnosing ? "Checking…" : "Run checks"
                Material.background: page.colors.primary
                Material.foreground: page.colors.onPrimary
                Material.roundedScale: Material.FullScale
                enabled: !bridge.busy && bridge.configValid
                onClicked: bridge.runDiagnostics()
                SoftwareSurface { surface: diagnosticsButton.background }
            }
        }

        ProgressBar {
            visible: bridge.diagnosing
            Layout.fillWidth: true
            indeterminate: true
            Accessible.name: "Checking Wayland backends"
        }
        Label {
            visible: bridge.running || bridge.diagnostics.length === 0
            text: bridge.running ? "Stop the macro before running checks."
                : bridge.diagnosing ? "Querying Hyprland and capturing one frame. This can take a few seconds."
                : "Check the Hyprland session, screen capture, Sober window, and input permissions here."
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: page.colors.muted
            Layout.topMargin: 16
        }

        Repeater {
            model: bridge.diagnostics
            ColumnLayout {
                required property var modelData
                Layout.fillWidth: true
                spacing: 10
                RowLayout {
                    Layout.fillWidth: true
                    Label { text: modelData.name; font.pixelSize: 16; font.weight: Font.Medium; Layout.fillWidth: true }
                    Label {
                        text: modelData.ok ? "Ready" : "Needs attention"
                        color: modelData.ok ? page.colors.success : page.colors.error
                        font.pixelSize: 13
                        font.weight: Font.Medium
                    }
                }
                Label {
                    text: modelData.detail
                    textFormat: Text.PlainText
                    color: page.colors.muted
                    Layout.fillWidth: true
                    wrapMode: Text.WrapAnywhere
                    font.pixelSize: 13
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: page.colors.outline; Layout.topMargin: 6 }
            }
        }

        Label {
            text: "Permission changes are never automatic. See README → Requirements for input-group and uinput setup."
            color: page.colors.muted
            Layout.fillWidth: true
            Layout.topMargin: 12
            Layout.bottomMargin: 16
            wrapMode: Text.Wrap
            font.pixelSize: 12
        }
    }
}
