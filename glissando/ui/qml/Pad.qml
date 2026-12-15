import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// A drawing of the touchpad that plays a gesture, or shows the fingers that are on it now.
Item {
    id: root
    property string slot: ""              // for example "swipe:3:up"
    property var contacts: null           // live fingers in mm, instead of a drawn gesture
    property real padWidth: 120
    property real padHeight: 75
    property string caption: ""
    property real edgeMm: 8

    readonly property bool still: Kirigami.Units.longDuration <= 1  // animations are off in System Settings
    readonly property var parts: slot.split(":")
    readonly property string kind: parts[0]
    readonly property bool drawn: contacts === null && slot !== ""
    readonly property int fingers: kind === "edge" ? 1 : Number(parts[1])

    implicitWidth: 420
    implicitHeight: implicitWidth * padHeight / padWidth

    function flash() { ripple.restart() }

    // Where finger i is at time t, in fractions of the pad.
    function place(i, t) {
        const way = parts[2], middle = i - (fingers - 1) / 2
        const ratio = padWidth / padHeight
        if (kind === "edge") {
            if (parts[1] === "top")
                return Qt.point(way === "right" ? 0.28 + 0.44 * t : 0.72 - 0.44 * t, 0.05)
            return Qt.point(parts[1] === "left" ? 0.035 : 0.965, way === "down" ? 0.24 + 0.52 * t : 0.76 - 0.52 * t)
        }
        const x = 0.5 + middle * 0.13, y = 0.52 - (1 - Math.abs(middle) / 2) * 0.09
        if (kind === "swipe") {
            const move = t - 0.5
            return Qt.point(x + (way === "right" ? move : way === "left" ? -move : 0) * 0.36,
                            y + (way === "down" ? move : way === "up" ? -move : 0) * 0.5)
        }
        if (kind === "pinch" || kind === "rotate") {
            let r = 0.28, a = i * 2 * Math.PI / fingers - Math.PI / 4
            if (kind === "pinch") r = way === "in" ? 0.38 - 0.22 * t : 0.16 + 0.22 * t
            else a += (way === "right" ? 1 : -1) * t * 1.1
            return Qt.point(0.5 + Math.cos(a) * r / ratio, 0.5 + Math.sin(a) * r)
        }
        return Qt.point(x, y)
    }

    property real t: 1
    SequentialAnimation on t {
        id: play
        running: root.drawn && !root.still && root.visible
        loops: Animation.Infinite
        NumberAnimation { from: 0; to: 1; duration: 900; easing.type: Easing.InOutCubic }
        PauseAnimation { duration: 700 }
    }
    onSlotChanged: if (play.running) play.restart(); else t = 1
    Accessible.role: Accessible.Graphic
    Accessible.name: caption

    Rectangle {
        id: pad
        anchors.fill: parent
        radius: width * 0.045
        color: Brand.ink
        border { width: 1; color: Brand.line }
        clip: true

        Grid {  // a faint grid gives a sense of scale
            anchors.fill: parent
            anchors.margins: parent.width / 24
            columns: 11; rows: 7
            Repeater {
                model: 77
                Item {
                    width: parent.width / 11; height: parent.height / 7
                    Rectangle { anchors.centerIn: parent; width: 2; height: 2; radius: 1; color: Brand.line; opacity: 0.7 }
                }
            }
        }
        Repeater {  // edge sliders
            model: root.kind === "edge" && root.drawn ? 1 : 0
            Rectangle {
                readonly property bool across: root.parts[1] === "top"
                readonly property real side: pad.width * root.edgeMm / 8 * Math.min(8, root.padWidth * 0.08) / root.padWidth
                readonly property real inset: pad.radius
                x: across ? inset : root.parts[1] === "right" ? pad.width - width : 0
                y: across ? 0 : inset
                radius: Math.min(width, height) / 4
                width: across ? pad.width - 2 * inset : side
                height: across ? pad.height * 0.05 * root.edgeMm / 8 + 4 : pad.height - 2 * inset
                color: Brand.coral; opacity: 0.22
            }
        }
        Repeater {
            model: root.drawn ? root.fingers : 0
            Finger {
                required property int index
                readonly property bool resting: root.kind === "hold" || root.kind === "tap"
                readonly property point now: root.place(index, root.t)
                readonly property point start: root.place(index, Math.max(0, root.t - 0.75))
                tip: pad.width * 0.032
                x: now.x * pad.width; y: now.y * pad.height
                from: resting ? Qt.point(0, 0) : Qt.point((start.x - now.x) * pad.width, (start.y - now.y) * pad.height)
                opacity: root.kind === "tap" && !root.still ? (root.t > 0.35 && root.t < 0.65 ? 1 : 0.3) : 1
                Rectangle {  // holding fills a ring
                    visible: parent.resting
                    readonly property real grow: root.kind === "hold" ? root.t : (root.t > 0.35 && root.t < 0.65 ? 1 : 0)
                    width: parent.tip * (2 + 2 * grow); height: width; radius: width / 2
                    x: -width / 2; y: -width / 2
                    color: "transparent"; border { width: 2; color: Brand.coral }
                    opacity: grow * 0.7
                }
            }
        }
        Repeater {
            model: root.contacts ? root.contacts : []
            Finger {
                required property var modelData
                tip: pad.width * 0.04
                x: modelData.x / root.padWidth * pad.width
                y: modelData.y / root.padHeight * pad.height
            }
        }
        Rectangle {
            id: glow
            anchors.fill: parent; radius: parent.radius
            color: "transparent"; border { width: 3; color: Brand.coral }
            opacity: 0
            SequentialAnimation {
                id: ripple
                NumberAnimation { target: glow; property: "opacity"; to: 1; duration: 60 }
                NumberAnimation { target: glow; property: "opacity"; to: 0; duration: 700; easing.type: Easing.OutCubic }
            }
        }
    }
}
