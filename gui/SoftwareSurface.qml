import QtQuick

Binding {
    required property Item surface
    target: surface
    property: "layer.enabled"
    value: false
    // Qt Material's elevation shaders otherwise hide the fill in software mode.
    // Leave the native background, ripple, and hardware elevation untouched.
    when: surface !== null && surface.GraphicsInfo.api === GraphicsInfo.Software
}
