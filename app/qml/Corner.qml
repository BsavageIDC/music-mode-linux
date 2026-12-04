import QtQuick
import QtQuick.Window

// The small neon button in the top-right corner of the desktop.
// Wayland doesn't let apps place their own windows, so there the tray icon and app launcher do this job.
Window {
    id: corner
    width: 46
    height: 46
    x: Screen.virtualX + Screen.width - width - 10
    y: Screen.virtualY + 10
    visible: cornerAllowed && !backend.shown && !testSize
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
    title: "Music Mode button"

    Rectangle {
        anchors.fill: parent
        color: area.containsMouse ? "#FCEE0A" : "#E6050508"
        border.color: "#FCEE0A"
        border.width: 2
        Rectangle { x: -1; y: parent.height - 7; width: 7; height: 7; color: "#00F0FF" }
        Text {
            anchors.centerIn: parent
            text: "♪"
            color: area.containsMouse ? "#050508" : "#FCEE0A"
            font.pixelSize: 24
            font.bold: true
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: Qt.PointingHandCursor
        onClicked: function (m) { m.button === Qt.RightButton ? backend.showMenu() : backend.show() }
    }
}
