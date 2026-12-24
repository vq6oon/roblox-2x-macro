import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Controls.Material.impl
import QtQuick.Layouts

Rectangle {
    id: root
    required property var colors
    required property string currentValue
    property bool compact: false
    property bool motionEnabled: true
    signal selected(string value)

    readonly property int inset: 4
    readonly property var choices: [
        {
            value: "system",
            label: "System",
            icon: "icons/theme-system.svg",
            tooltip: "System theme — follows your desktop"
        },
        {
            value: "light",
            label: "Light",
            icon: "icons/theme-light.svg",
            tooltip: "Light theme"
        },
        {
            value: "dark",
            label: "Dark",
            icon: "icons/theme-dark.svg",
            tooltip: "Dark theme"
        }
    ]

    implicitWidth: row.implicitWidth + inset * 2
    implicitHeight: 48
    radius: height / 2
    color: colors.container
    Accessible.role: Accessible.Grouping
    Accessible.name: "Color theme"

    RowLayout {
        id: row
        anchors.fill: parent
        anchors.margins: root.inset
        spacing: 2

        Repeater {
            id: options
            model: root.choices

            Button {
                id: segment
                required property var modelData
                required property int index
                readonly property bool selected: root.currentValue === modelData.value

                objectName: "themeOption-" + modelData.value
                Layout.fillHeight: true
                topInset: 0
                bottomInset: 0
                leftInset: 0
                rightInset: 0
                verticalPadding: 0
                leftPadding: root.compact ? 11 : 12
                rightPadding: root.compact ? 11 : 13
                spacing: 6
                flat: true
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                text: modelData.label
                display: root.compact ? AbstractButton.IconOnly : AbstractButton.TextBesideIcon
                icon.source: modelData.icon
                icon.width: 18
                icon.height: 18
                icon.color: selected ? colors.onPrimary : colors.text
                font.pixelSize: 13
                font.weight: Font.Medium
                Material.background: "transparent"
                Material.foreground: selected ? colors.onPrimary : colors.text
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.tooltip
                Accessible.description: "Appearance preference"
                Accessible.checkable: true
                Accessible.checked: selected
                KeyNavigation.left: index > 0 ? options.itemAt(index - 1) : null
                KeyNavigation.right: index < options.count - 1 ? options.itemAt(index + 1) : null
                ToolTip.visible: hovered
                ToolTip.delay: 450
                ToolTip.text: modelData.tooltip
                onClicked: root.selected(modelData.value)

                background: Rectangle {
                    implicitWidth: 40
                    implicitHeight: 40
                    radius: height / 2
                    color: "transparent"

                    Rectangle {
                        anchors.fill: parent
                        radius: parent.radius
                        color: root.colors.primary
                        opacity: segment.selected ? 1 : 0
                        Behavior on opacity {
                            enabled: root.motionEnabled
                            NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
                        }
                    }
                    Rectangle {
                        anchors.fill: parent
                        radius: parent.radius
                        color: segment.selected ? root.colors.onPrimary : root.colors.text
                        opacity: segment.hovered && !segment.down ? 0.1 : 0
                        Behavior on opacity {
                            enabled: root.motionEnabled
                            NumberAnimation { duration: 120; easing.type: Easing.OutCubic }
                        }
                    }
                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: parent.radius - 1
                        color: "transparent"
                        border.width: segment.visualFocus ? 2 : 0
                        border.color: segment.selected ? root.colors.onPrimary : root.colors.primary
                    }
                    Ripple {
                        clip: true
                        clipRadius: parent.radius
                        width: parent.width
                        height: parent.height
                        pressed: segment.pressed
                        anchor: segment
                        active: segment.enabled && (segment.down || segment.visualFocus || segment.hovered)
                        color: segment.selected ? root.colors.onPrimary : root.colors.primary
                    }
                }
            }
        }
    }
}
