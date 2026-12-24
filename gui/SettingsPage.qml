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
            Label {
                text: bridge.running ? "Stop the session to edit settings."
                    : bridge.dirty ? "Unsaved changes · starting also saves settings."
                    : "Settings apply to the next session."
                color: page.colors.muted
                font.pixelSize: 13
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }
            Button {
                objectName: "reloadSettings"
                text: "Reload"
                flat: true
                enabled: !bridge.busy
                onClicked: bridge.reloadSettings()
                ToolTip.visible: hovered
                ToolTip.text: "Discard form edits and reload the file."
            }
            Button {
                id: saveButton
                objectName: "saveSettings"
                text: "Save settings"
                Material.background: page.colors.primary
                Material.foreground: page.colors.onPrimary
                Material.roundedScale: Material.FullScale
                enabled: !bridge.busy && bridge.configValid && bridge.dirty
                onClicked: bridge.saveSettings()
                SoftwareSurface { surface: saveButton.background }
            }
        }

        Switch {
            objectName: "animationsSwitch"
            text: "Interface animations"
            checked: bridge.animationsEnabled
            onToggled: bridge.setAnimationsEnabled(checked)
        }
        Label {
            text: "Short transitions with blur on supported graphics. Turn off for reduced motion."
            color: page.colors.muted
            font.pixelSize: 13
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
        Label {
            text: "Colors: " + bridge.paletteSource + ". Wallpaper palette updates apply automatically."
            color: page.colors.muted
            font.pixelSize: 13
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }

        ColumnLayout {
            Layout.fillWidth: true
            enabled: !bridge.busy && bridge.configValid
            spacing: 16

            Label { text: "Detection & timing"; font.pixelSize: 18; font.weight: Font.Medium }
            GridLayout {
                Layout.fillWidth: true
                columns: page.width < 700 ? 2 : 3
                columnSpacing: 16
                rowSpacing: 12
                Repeater {
                    model: [
                        { key: "scan_interval_ms", title: "Scan interval · ms", low: 10, high: 5000 },
                        { key: "click_interval_min_ms", title: "Min. click interval · ms", low: 10, high: 10000 },
                        { key: "click_interval_max_ms", title: "Max. click interval · ms", low: 10, high: 10000 },
                        { key: "click_hold_ms", title: "Click hold · ms", low: 8, high: 2000 },
                        { key: "click_jitter_radius_px", title: "Click jitter · px", low: 0, high: 100 }
                    ]
                    NumberField {
                        required property var modelData
                        Layout.fillWidth: true
                        settingKey: modelData.key
                        title: modelData.title
                        minimum: modelData.low
                        maximum: modelData.high
                    }
                }
            }

            Label { text: "Scan region"; font.pixelSize: 18; font.weight: Font.Medium; Layout.topMargin: 8 }
            ComboBox {
                id: scanMode
                objectName: "scanMode"
                Layout.fillWidth: true
                model: ["Full playfield", "Local region around anchor"]
                currentIndex: bridge.settings.mode === "local_roi" ? 1 : 0
                Accessible.name: "Scan mode"
                onActivated: bridge.setSetting("mode", currentIndex === 0 ? "full" : "local_roi")
                SoftwareSurface { surface: scanMode.popup.background }
            }
            Label {
                text: "Full playfield uses playfield_box from your JSON. Local mode uses the screen coordinates below."
                color: page.colors.muted
                font.pixelSize: 13
                Layout.fillWidth: true
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 16
                NumberField { Layout.fillWidth: true; settingKey: "anchor_x"; title: "Anchor X · px"; minimum: -32767 }
                NumberField { Layout.fillWidth: true; settingKey: "anchor_y"; title: "Anchor Y · px"; minimum: -32767 }
                NumberField { Layout.fillWidth: true; settingKey: "search_radius_px"; title: "Radius · px"; minimum: 40; maximum: 2000 }
            }

            Label { text: "Safety & feedback"; font.pixelSize: 18; font.weight: Font.Medium; Layout.topMargin: 8 }
            Switch {
                text: "Only click while the game is focused"
                checked: bridge.settings.require_game_focus
                onToggled: bridge.setSetting("require_game_focus", checked)
            }
            Label {
                text: "Recommended. The macro pauses when you switch to another window, including this GUI."
                color: page.colors.muted
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                font.pixelSize: 13
            }
            Switch {
                text: "Sound feedback for global hotkeys"
                checked: bridge.settings.beep_feedback
                onToggled: bridge.setSetting("beep_feedback", checked)
            }

            Label { text: "Game window"; font.pixelSize: 18; font.weight: Font.Medium; Layout.topMargin: 8 }
            TextField {
                Layout.fillWidth: true
                text: bridge.settings.target_window_class
                placeholderText: "Window class"
                Material.containerStyle: Material.Outlined
                selectByMouse: true
                Accessible.name: "Target window class"
                onTextEdited: bridge.setSetting("target_window_class", text)
            }
            TextField {
                Layout.fillWidth: true
                text: bridge.settings.target_window_keywords
                placeholderText: "Title keywords, separated by commas"
                Material.containerStyle: Material.Outlined
                selectByMouse: true
                Accessible.name: "Game window title keywords, separated by commas"
                onTextEdited: bridge.setSetting("target_window_keywords", text)
            }

            Label { text: "Global hotkeys"; font.pixelSize: 18; font.weight: Font.Medium; Layout.topMargin: 8 }
            RowLayout {
                Layout.fillWidth: true
                spacing: 16
                Repeater {
                    model: [{ key: "toggle_key", label: "Toggle macro" }, { key: "quit_key", label: "Stop & quit" }]
                    ColumnLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 4
                        Label { text: modelData.label; font.pixelSize: 13 }
                        ComboBox {
                            id: hotkeyPicker
                            Layout.fillWidth: true
                            model: bridge.hotkeyOptions
                            currentIndex: bridge.hotkeyOptions.indexOf(String(bridge.settings[modelData.key]))
                            Accessible.name: modelData.label + " hotkey"
                            onActivated: bridge.setSetting(modelData.key, currentText)
                            SoftwareSurface { surface: hotkeyPicker.popup.background }
                        }
                    }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: page.colors.outline; Layout.topMargin: 8 }
        Label {
            text: "Configuration: " + bridge.configPath
                + "\nDetector thresholds, playfield bounds, and additional JSON keys are preserved."
            textFormat: Text.PlainText
            color: page.colors.muted
            font.pixelSize: 12
            Layout.fillWidth: true
            Layout.bottomMargin: 16
            wrapMode: Text.WrapAnywhere
        }
    }
}
