import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtWebEngine

// Music Mode: the full-screen music screen.
Window {
    id: win
    title: "Music Mode"
    color: "#050508"
    visible: false
    width: testW > 0 ? testW : Screen.width
    height: testH > 0 ? testH : Screen.height

    readonly property int testW: testSize ? parseInt(testSize.split("x")[0]) : 0
    readonly property int testH: testSize ? parseInt(testSize.split("x")[1]) : 0
    readonly property color yellow: "#FCEE0A"
    readonly property color cyan: "#00F0FF"
    readonly property color red: "#FF003C"
    readonly property color green: "#00FF9C"
    readonly property color magenta: "#FF00E5"
    readonly property color ink: "#050508"
    // the layout is drawn for 1500 x 980 and shrinks evenly on smaller screens
    readonly property real fit: Math.min(1, width / 1500, height / 980)
    readonly property string uiFont: pick(["Bahnschrift", "Rajdhani", "Barlow Condensed", "Saira Condensed",
                                           "Roboto Condensed", "Ubuntu Condensed", "DejaVu Sans Condensed",
                                           "Noto Sans", "DejaVu Sans"])
    readonly property string monoFont: pick(["JetBrains Mono", "Consolas", "Ubuntu Mono", "DejaVu Sans Mono",
                                             "Liberation Mono", "Noto Sans Mono", "monospace"])
    property bool ytOpen: false
    property var now: backend.now
    property var lib: backend.lib
    property var vol: backend.volume

    function pick(list) {
        var have = Qt.fontFamilies()
        for (var i = 0; i < list.length; i++)
            if (have.indexOf(list[i]) >= 0) return list[i]
        return list[list.length - 1]
    }
    function srcColor(s) {
        return s === "SPOTIFY" ? green : s === "YOUTUBE" ? red : s === "LOCAL" ? yellow : cyan
    }

    onClosing: function (close) { close.accepted = false; backend.hide() }

    Shortcut {
        sequences: ["Esc"]
        context: Qt.WindowShortcut
        onActivated: win.ytOpen ? backend.closeYt() : backend.hide()
    }
    Connections {
        target: backend
        function onYtRequested(url) {
            ytLoader.active = true
            ytLoader.item.url = url
            win.ytOpen = true
        }
        function onYtClosed() {
            if (ytLoader.item) ytLoader.item.url = "about:blank"
            win.ytOpen = false
        }
    }

    // ------------------------------------------------------------ background
    Image {
        anchors.fill: parent
        source: backend.wallpaper
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        sourceSize.width: 1920
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#C8050508" }
            GradientStop { position: 0.55; color: "#B0050508" }
            GradientStop { position: 1.0; color: "#E6050508" }
        }
    }
    Image { anchors.fill: parent; source: gridTile; fillMode: Image.Tile; opacity: 0.06 }
    Image { anchors.fill: parent; source: scanTile; fillMode: Image.Tile }

    // ------------------------------------------------------------ small building blocks
    component Bracket: Item {
        property color c: win.yellow
        property bool fx: false
        property bool fy: false
        width: 46; height: 46
        Rectangle { width: 46; height: 3; color: parent.c; x: 0; y: parent.fy ? 43 : 0 }
        Rectangle { width: 3; height: 46; color: parent.c; x: parent.fx ? 43 : 0; y: 0 }
    }

    component Btn: Rectangle {
        id: b
        property string text: ""
        property string sub: ""
        property color accent: win.yellow
        property bool filled: false
        property int size: 15
        signal clicked()
        implicitWidth: label.implicitWidth + 36
        implicitHeight: 40
        color: filled ? (area.containsMouse ? Qt.lighter(accent, 1.15) : accent)
                      : (area.containsMouse ? Qt.rgba(accent.r, accent.g, accent.b, 0.16) : "#99050508")
        border.color: accent
        border.width: 1
        Column {
            anchors.centerIn: parent
            spacing: 2
            Text {
                id: label
                anchors.horizontalCenter: parent.horizontalCenter
                text: b.text
                color: b.filled ? win.ink : b.accent
                font.family: win.uiFont; font.pixelSize: b.size; font.bold: true; font.letterSpacing: 2
            }
            Text {
                visible: b.sub !== ""
                anchors.horizontalCenter: parent.horizontalCenter
                text: b.sub
                color: b.filled ? win.ink : "#C8FFFFFF"
                font.family: win.monoFont; font.pixelSize: 11; font.letterSpacing: 1
            }
        }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: b.clicked() }
    }

    component Field: TextField {
        color: "white"
        font.family: win.monoFont
        font.pixelSize: 16
        placeholderTextColor: "#7A00F0FF"
        selectByMouse: true
        leftPadding: 16
        verticalAlignment: TextInput.AlignVCenter
        background: Rectangle {
            color: "#CC050508"
            border.color: parent.activeFocus ? win.yellow : "#8000F0FF"
            border.width: 1
        }
    }

    // ------------------------------------------------------------ the screen, scaled to fit
    Item {
        id: stage
        width: win.width / win.fit
        height: win.height / win.fit
        scale: win.fit
        transformOrigin: Item.TopLeft

        Bracket { x: 24; y: 24 }
        Bracket { x: stage.width - 70; y: 24; fx: true }
        Bracket { x: 24; y: stage.height - 70; fy: true; c: win.cyan }
        Bracket { x: stage.width - 70; y: stage.height - 70; fx: true; fy: true; c: win.cyan }

        // header
        Row {
            x: 60; y: 44
            spacing: 22
            Text {
                text: "// MUSIC_MODE"
                color: win.yellow
                font.family: win.uiFont; font.pixelSize: 28; font.bold: true; font.letterSpacing: 4
            }
            Text {
                anchors.baseline: parent.children[0].baseline
                text: "SYS.AUDIO ▮ ONLINE"
                color: win.cyan
                font.family: win.monoFont; font.pixelSize: 14; font.letterSpacing: 2
            }
        }
        Btn {
            x: stage.width - width - 60; y: 40
            text: "✕"; accent: win.red; implicitWidth: 44; implicitHeight: 40; size: 18
            onClicked: backend.hide()
        }

        // ---------------------------------------------------------- left column
        Column {
            id: left
            x: 60
            width: 920
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: 10
            spacing: 22

            // glitch clock
            Item {
                id: clock
                width: 920; height: 200
                property string t: "00:00"
                property real gx: 0
                property real gy: 0
                Timer {
                    interval: 1000; running: backend.shown; repeat: true; triggeredOnStart: true
                    onTriggered: {
                        var d = new Date()
                        clock.t = Qt.formatTime(d, "hh:mm")
                        dateText.text = Qt.formatDate(d, "ddd").toUpperCase() + " // " +
                                        Qt.formatDate(d, "dd.MMM.yyyy").toUpperCase() + " // SECTOR_07"
                    }
                }
                Timer {
                    interval: 2600; running: backend.shown; repeat: true
                    onTriggered: { clock.gx = (Math.random() - 0.5) * 18; clock.gy = (Math.random() - 0.5) * 6; settle.restart() }
                }
                Timer { id: settle; interval: 140; onTriggered: { clock.gx = 0; clock.gy = 0 } }
                Text {
                    x: -4 + clock.gx; y: clock.gy
                    text: clock.t; color: win.cyan; opacity: 0.55
                    font.family: win.uiFont; font.pixelSize: 190; font.bold: true
                }
                Text {
                    x: 4 - clock.gx; y: -clock.gy
                    text: clock.t; color: win.magenta; opacity: 0.55
                    font.family: win.uiFont; font.pixelSize: 190; font.bold: true
                }
                Text {
                    text: clock.t; color: win.yellow
                    font.family: win.uiFont; font.pixelSize: 190; font.bold: true
                }
            }
            Text {
                id: dateText
                color: win.cyan
                font.family: win.monoFont; font.pixelSize: 18; font.letterSpacing: 3
            }

            // now playing
            Rectangle {
                width: 920; height: 150
                color: "#C7050508"
                border.color: "#6600F0FF"
                Rectangle { width: 5; height: parent.height; color: win.srcColor(win.now.source || "") }
                Rectangle {
                    id: artBox
                    x: 20; y: 15; width: 120; height: 120
                    color: "#1A00F0FF"; border.color: "#5500F0FF"
                    Text {
                        anchors.centerIn: parent
                        visible: art.status !== Image.Ready
                        text: "♪"; color: win.cyan; opacity: 0.6
                        font.pixelSize: 56
                    }
                    Image {
                        id: art
                        anchors.fill: parent; anchors.margins: 1
                        source: win.now.art || ""
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true
                        sourceSize.width: 240
                    }
                }
                Column {
                    x: 162; y: 18
                    width: parent.width - 182
                    spacing: 8
                    Row {
                        spacing: 12
                        Rectangle {
                            width: srcLabel.implicitWidth + 18; height: 22
                            color: win.srcColor(win.now.source || "")
                            Text {
                                id: srcLabel
                                anchors.centerIn: parent
                                text: win.now.title ? "NOW_PLAYING // " + win.now.source : "NO_SIGNAL"
                                color: win.ink
                                font.family: win.monoFont; font.pixelSize: 12; font.bold: true; font.letterSpacing: 1
                            }
                        }
                        Text {
                            text: win.now.title ? (win.now.playing ? "▶ LIVE" : "❚❚ PAUSED") : ""
                            color: win.now.playing ? win.green : "#AAFFFFFF"
                            font.family: win.monoFont; font.pixelSize: 12; font.letterSpacing: 1
                        }
                    }
                    Text {
                        width: parent.width
                        text: win.now.title || "Nothing playing"
                        color: "white"
                        elide: Text.ElideRight
                        font.family: win.uiFont; font.pixelSize: 34; font.bold: true
                    }
                    Text {
                        width: parent.width
                        text: win.now.title ? (win.now.artist || "") : "Play something on Spotify, YouTube or from the LOCAL tab."
                        color: win.cyan
                        elide: Text.ElideRight
                        font.family: win.uiFont; font.pixelSize: 20
                    }
                }
            }

            // player bar
            Rectangle {
                width: 920; height: 72
                color: "#C7050508"
                border.color: "#4400F0FF"
                Row {
                    id: transport
                    x: 16; anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    Btn { text: "◀◀"; accent: win.cyan; implicitWidth: 56; size: 14; enabled: win.now.controls; opacity: enabled ? 1 : 0.4; onClicked: backend.media("prev") }
                    Btn { text: win.now.playing ? "❚❚" : "▶"; filled: true; implicitWidth: 64; implicitHeight: 44; size: 17; enabled: win.now.controls; opacity: enabled ? 1 : 0.4; onClicked: backend.media("toggle") }
                    Btn { text: "▶▶"; accent: win.cyan; implicitWidth: 56; size: 14; enabled: win.now.controls; opacity: enabled ? 1 : 0.4; onClicked: backend.media("next") }
                }
                Text {
                    id: timeText
                    x: transport.x + transport.width + 22
                    anchors.verticalCenter: parent.verticalCenter
                    width: 120
                    text: win.now.time || "--:-- / --:--"
                    color: win.cyan
                    font.family: win.monoFont; font.pixelSize: 14
                }
                Rectangle {
                    id: track
                    x: timeText.x + timeText.width + 6
                    width: volBox.x - x - 26; height: 6
                    anchors.verticalCenter: parent.verticalCenter
                    color: "#3300F0FF"
                    Rectangle {
                        height: parent.height
                        width: parent.width * Math.max(0, Math.min(1, win.now.frac || 0))
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: win.yellow }
                            GradientStop { position: 1; color: win.magenta }
                        }
                    }
                }
                Row {
                    id: volBox
                    x: parent.width - width - 18
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    opacity: win.vol.ok ? 1 : 0.35
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: win.vol.muted ? "VOL ✕" : "VOL"
                        color: win.vol.muted ? win.red : win.yellow
                        font.family: win.monoFont; font.pixelSize: 13; font.bold: true
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.toggleMute() }
                    }
                    Item {
                        width: 160; height: 24
                        anchors.verticalCenter: parent.verticalCenter
                        Rectangle { width: parent.width; height: 4; anchors.verticalCenter: parent.verticalCenter; color: "#3300F0FF" }
                        Rectangle {
                            width: parent.width * win.vol.level; height: 4
                            anchors.verticalCenter: parent.verticalCenter; color: win.cyan
                        }
                        Rectangle {
                            x: parent.width * win.vol.level - 5; width: 10; height: 18
                            anchors.verticalCenter: parent.verticalCenter; color: win.yellow
                        }
                        MouseArea {
                            anchors.fill: parent
                            enabled: win.vol.ok
                            cursorShape: Qt.PointingHandCursor
                            function setAt(mx) { backend.setVolume(Math.max(0, Math.min(1, mx / width))) }
                            onPressed: function (m) { setAt(m.x) }
                            onPositionChanged: function (m) { if (pressed) setAt(m.x) }
                        }
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 40
                        text: Math.round(win.vol.level * 100) + "%"
                        color: win.cyan
                        font.family: win.monoFont; font.pixelSize: 13
                    }
                }
            }

            // quick links
            Row {
                spacing: 20
                topPadding: 8
                Btn { implicitWidth: 240; implicitHeight: 72; size: 20; text: "SPOTIFY"; sub: "> LAUNCH_APP"; accent: win.green; onClicked: backend.quick("spotify") }
                Btn { implicitWidth: 240; implicitHeight: 72; size: 20; text: "YOUTUBE"; sub: "> PLAY_HERE // NO_ADS"; accent: win.red; onClicked: backend.quick("youtube") }
                Btn { implicitWidth: 240; implicitHeight: 72; size: 20; text: "YT MUSIC"; sub: "> PLAY_HERE // NO_ADS"; accent: win.magenta; onClicked: backend.quick("ytmusic") }
            }

            // search
            Column {
                spacing: 8
                Field {
                    id: search
                    width: 680; height: 54
                    font.pixelSize: 18
                    placeholderText: "SEARCH_ ..."
                    function go(m) {
                        var where = (m & Qt.ControlModifier) ? "ytmusic" : (m & Qt.ShiftModifier) ? "youtube" : "spotify"
                        backend.search(where, text)
                        text = ""
                    }
                    Keys.onReturnPressed: function (e) { go(e.modifiers) }
                    Keys.onEnterPressed: function (e) { go(e.modifiers) }
                }
                Text {
                    text: "[ENTER] SPOTIFY   [SHIFT+ENTER] YOUTUBE   [CTRL+ENTER] YT MUSIC"
                    color: "#9900F0FF"
                    font.family: win.monoFont; font.pixelSize: 12; font.letterSpacing: 1
                }
            }
        }

        // ---------------------------------------------------------- library panel
        Rectangle {
            id: panel
            x: stage.width - width - 60
            y: 110
            width: 420
            height: stage.height - y - 100
            color: "#D9050508"
            border.color: "#6600F0FF"

            Text {
                x: 18; y: 16
                text: "// LIBRARY"
                color: win.yellow
                font.family: win.uiFont; font.pixelSize: 20; font.bold: true; font.letterSpacing: 3
            }
            Btn {
                x: parent.width - width - 14; y: 10
                text: "⟳"; accent: win.cyan; implicitWidth: 40; implicitHeight: 34; size: 18
                onClicked: backend.refresh()
            }

            // tabs (skewed pills)
            Row {
                id: tabs
                x: 22; y: 58
                spacing: 12
                Repeater {
                    model: [["SPOTIFY", "spotify", win.green], ["YOUTUBE", "youtube", win.red], ["LOCAL", "local", win.yellow]]
                    Item {
                        id: tab
                        width: 112; height: 32
                        property bool on: win.lib.tab === modelData[1]
                        Rectangle {
                            anchors.fill: parent
                            color: tab.on ? modelData[2] : (tabArea.containsMouse ? "#22FFFFFF" : "transparent")
                            border.color: modelData[2]
                            transform: Matrix4x4 { matrix: Qt.matrix4x4(1, -0.25, 0, 4, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1) }
                        }
                        Text {
                            anchors.centerIn: parent
                            text: modelData[0]
                            color: tab.on ? win.ink : modelData[2]
                            font.family: win.uiFont; font.pixelSize: 14; font.bold: true; font.letterSpacing: 2
                        }
                        MouseArea { id: tabArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: backend.openTab(modelData[1]) }
                    }
                }
            }

            // Spotify linking box
            Column {
                id: setup
                visible: win.lib.setup === true
                x: 18; y: tabs.y + tabs.height + 16
                width: parent.width - 36
                spacing: 8
                Text {
                    text: "// LINK_SPOTIFY [OPTIONAL]"
                    color: win.green
                    font.family: win.monoFont; font.pixelSize: 13; font.bold: true; font.letterSpacing: 2
                }
                Text {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "See your playlists and Liked Songs here: open DASHBOARD, create an app (tick Web API, Redirect URI " +
                          "http://127.0.0.1:8888/callback), then paste its Client ID and press CONNECT."
                    color: "#CCFFFFFF"
                    font.family: win.uiFont; font.pixelSize: 13
                }
                Field {
                    id: cid
                    width: parent.width; height: 38
                    font.pixelSize: 13
                    placeholderText: "CLIENT_ID"
                    text: backend.clientId
                    Keys.onReturnPressed: backend.connect_spotify(text)
                }
                Row {
                    spacing: 10
                    Btn { text: "CONNECT"; filled: true; accent: win.green; size: 13; implicitHeight: 34; onClicked: backend.connect_spotify(cid.text) }
                    Btn { text: "DASHBOARD"; accent: win.cyan; size: 13; implicitHeight: 34; onClicked: backend.dashboard() }
                }
                Text {
                    visible: text !== ""
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: backend.setupStatus
                    color: text.indexOf("!") === 0 ? win.red : win.cyan
                    font.family: win.monoFont; font.pixelSize: 12
                }
                Rectangle { width: parent.width; height: 1; color: "#4400F0FF" }
            }

            ListView {
                id: list
                x: 10
                y: setup.visible ? setup.y + setup.height + 6 : tabs.y + tabs.height + 14
                width: parent.width - 20
                height: (statusText.visible ? statusText.y - 8 : parent.height - 12) - y
                clip: true
                model: win.lib.items
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded
                    background: Item {}
                    contentItem: Rectangle { implicitWidth: 4; radius: 2; color: win.cyan; opacity: 0.6 }
                }
                delegate: Loader {
                    width: list.width - 8
                    property var d: modelData
                    sourceComponent: d.kind === "header" ? headerRow : d.kind === "note" ? noteRow : d.kind === "buttons" ? buttonRow
                                   : d.kind === "playlist" ? playlistRow : itemRow
                }
            }
            Text {
                id: statusText
                visible: (win.lib.status || "") !== ""
                x: 18
                y: parent.height - height - 12
                width: parent.width - 36
                wrapMode: Text.WordWrap
                text: win.lib.status || ""
                color: text.indexOf("!") === 0 ? win.red : win.green
                font.family: win.monoFont; font.pixelSize: 12
            }
        }

        Component {
            id: headerRow
            Item {
                height: 36
                Text {
                    x: 8; y: 12
                    text: "// " + d.text
                    color: win.yellow
                    font.family: win.monoFont; font.pixelSize: 13; font.bold: true; font.letterSpacing: 2
                }
                Rectangle { x: 8; y: 33; width: parent.width - 8; height: 1; color: "#44FCEE0A" }
            }
        }
        Component {
            id: noteRow
            Item {
                height: noteText.implicitHeight + 14
                Text {
                    id: noteText
                    x: 8; y: 7
                    width: parent.width - 16
                    wrapMode: Text.WordWrap
                    text: d.text
                    color: "#B3FFFFFF"
                    font.family: win.uiFont; font.pixelSize: 14
                }
            }
        }
        Component {
            id: buttonRow
            Item {
                height: 50
                Row {
                    x: 8; y: 8
                    spacing: 10
                    Repeater {
                        model: d.buttons
                        Btn {
                            text: modelData.text
                            size: 13; implicitHeight: 34
                            filled: modelData.style === "primary"
                            accent: modelData.style === "back" ? win.cyan : win.yellow
                            onClicked: backend.activate(modelData.target)
                        }
                    }
                }
            }
        }
        Component {
            id: playlistRow
            Item {
                height: 104
                Rectangle {
                    x: 8; y: 8; width: 88; height: 88
                    color: "#1A00F0FF"
                    Image { anchors.fill: parent; source: d.img || ""; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 176 }
                }
                Column {
                    x: 110; y: 22
                    width: parent.width - 118
                    spacing: 6
                    Text { width: parent.width; text: d.title; color: "white"; elide: Text.ElideRight; font.family: win.uiFont; font.pixelSize: 22; font.bold: true }
                    Text { width: parent.width; text: d.sub; color: win.cyan; elide: Text.ElideRight; font.family: win.monoFont; font.pixelSize: 12 }
                }
            }
        }
        Component {
            id: itemRow
            Rectangle {
                height: d.wide ? 72 : 58
                color: rowArea.containsMouse ? "#2200F0FF" : "transparent"
                Rectangle {
                    id: thumb
                    x: 8
                    width: d.wide ? 100 : 44; height: d.wide ? 56 : 44
                    anchors.verticalCenter: parent.verticalCenter
                    color: "#1A00F0FF"
                    border.color: "#3300F0FF"
                    Text {
                        anchors.centerIn: parent
                        visible: !d.img
                        text: "♪"; color: win.cyan; opacity: 0.6; font.pixelSize: 20
                    }
                    Image {
                        anchors.fill: parent
                        visible: !!d.img
                        source: d.img || ""
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true
                        sourceSize.width: 200
                    }
                }
                Column {
                    x: thumb.x + thumb.width + 12
                    width: parent.width - x - 8
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 4
                    Text { width: parent.width; text: d.title; color: "white"; elide: Text.ElideRight; maximumLineCount: 1; font.family: win.uiFont; font.pixelSize: 15 }
                    Text { width: parent.width; text: d.sub; color: "#B300F0FF"; elide: Text.ElideRight; font.family: win.monoFont; font.pixelSize: 11 }
                }
                MouseArea { id: rowArea; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: backend.activate(d.target) }
            }
        }

        // footer
        Text {
            x: 60; y: stage.height - 58
            text: "AUDIO.SUBSYS // LINK_STABLE // SRC: SPOTIFY + YOUTUBE + LOCAL"
            color: "#8800F0FF"
            font.family: win.monoFont; font.pixelSize: 12; font.letterSpacing: 2
        }
        Text {
            x: stage.width - width - 60; y: stage.height - 58
            text: "V" + backend.version + " // [ESC] EXIT"
            color: "#88FCEE0A"
            font.family: win.monoFont; font.pixelSize: 12; font.letterSpacing: 2
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: backend.hide() }
        }
    }

    // ------------------------------------------------------------ YouTube player (ads blocked)
    Rectangle {
        id: yt
        anchors.fill: parent
        visible: win.ytOpen
        color: "black"
        Rectangle {
            id: ytBar
            width: parent.width
            height: 52 * Math.max(win.fit, 0.75)
            color: win.ink
            Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: win.yellow }
            Row {
                x: 20
                anchors.verticalCenter: parent.verticalCenter
                spacing: 14
                Btn { text: "◀ BACK"; accent: win.cyan; size: 13; implicitHeight: 34; onClicked: if (ytLoader.item) ytLoader.item.goBack() }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "// YOUTUBE_PLAYER // NO_ADS"
                    color: win.yellow
                    font.family: win.monoFont; font.pixelSize: 14; font.bold: true; font.letterSpacing: 2
                }
            }
            Row {
                x: parent.width - width - 20
                anchors.verticalCenter: parent.verticalCenter
                spacing: 10
                Btn { text: "OPEN IN BROWSER"; accent: win.cyan; size: 13; implicitHeight: 34; onClicked: if (ytLoader.item) Qt.openUrlExternally(ytLoader.item.url) }
                Btn { text: "✕ CLOSE  [ESC]"; accent: win.red; size: 13; implicitHeight: 34; onClicked: backend.closeYt() }
            }
        }
        Loader {
            id: ytLoader
            active: false
            anchors.top: ytBar.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            sourceComponent: WebEngineView {
                zoomFactor: Math.max(win.fit, 0.6)
                backgroundColor: "black"
                settings.playbackRequiresUserGesture: false
                settings.fullScreenSupportEnabled: true
                onFullScreenRequested: function (request) { request.accept() }
                onNewWindowRequested: function (request) { url = request.requestedUrl }
                Component.onCompleted: {
                    // ad blocking and the full-size player, added before any YouTube page script runs
                    for (var i = 0; i < ytScripts.length; i++) {
                        var s = WebEngine.script()
                        s.name = ytScripts[i].name
                        s.sourceCode = ytScripts[i].src
                        s.injectionPoint = WebEngineScript.DocumentCreation
                        s.worldId = WebEngineScript.MainWorld
                        s.runsOnSubFrames = false
                        userScripts.insert(s)
                    }
                }
            }
        }
    }
}
