import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ColumnLayout {
    id: field
    required property string settingKey
    required property string title
    property int minimum: 0
    property int maximum: 32767
    spacing: 4
    Label { text: field.title; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.Wrap }
    TextField {
        objectName: field.settingKey
        Layout.fillWidth: true
        text: String(bridge.settings[field.settingKey])
        selectByMouse: true
        Material.containerStyle: Material.Outlined
        validator: IntValidator { bottom: field.minimum; top: field.maximum }
        Accessible.name: field.title
        onTextEdited: bridge.setSetting(field.settingKey, text)
    }
}
