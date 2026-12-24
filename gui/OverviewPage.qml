import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id: page
    required property var colors
    Layout.minimumHeight: 0
    contentWidth: availableWidth
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

    ColumnLayout {
        width: page.availableWidth
        height: Math.max(implicitHeight, page.availableHeight)
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 6
            Layout.bottomMargin: 4
            spacing: 20
            Repeater {
                model: [
                    { label: "Clicks sent", value: String(bridge.clickCount) },
                    { label: "Boosts detected", value: String(bridge.detectionCount) },
                    { label: "Session time", value: bridge.uptime }
                ]
                ColumnLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: 6
                    Label { text: modelData.label; color: page.colors.muted; font.pixelSize: 13 }
                    Label { text: modelData.value; font.pixelSize: 28; font.weight: Font.Medium }
                }
            }
        }

        Label {
            text: bridge.dryRun
                ? "Dry-run counts each new boost once. Clicks sent stays at zero."
                : "One click per boost. The detector re-arms after the disc disappears."
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: page.colors.muted
            font.pixelSize: 13
        }

        RowLayout {
            Layout.fillWidth: true
            Label { text: "Activity"; font.pixelSize: 18; font.weight: Font.Medium; Layout.fillWidth: true }
            Button { text: "Copy log"; flat: true; enabled: bridge.logs.length > 0; onClicked: bridge.copyLog() }
            Button { text: "Clear"; flat: true; enabled: bridge.logs.length > 0; onClicked: bridge.clearLog() }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 100
            radius: 20
            color: page.colors.container

            ListView {
                id: activity
                objectName: "activityLog"
                anchors.fill: parent
                anchors.margins: 18
                clip: true
                spacing: 10
                model: bridge.logs
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                delegate: Label {
                    required property string modelData
                    width: ListView.view.width - 12
                    text: modelData
                    textFormat: Text.PlainText
                    wrapMode: Text.WrapAnywhere
                    color: page.colors.text
                    font.pixelSize: 13
                }
                Label {
                    anchors.centerIn: parent
                    width: parent.width - 20
                    text: "Your session activity will appear here.\nStart the macro or run a backend check."
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    lineHeight: 1.5
                    color: page.colors.muted
                    visible: bridge.logs.length === 0
                }
            }
        }

        Connections {
            target: bridge
            function onLogsChanged() {
                Qt.callLater(function() { activity.positionViewAtEnd() })
            }
        }
    }
}
