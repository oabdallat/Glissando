import QtQuick
import QtQuick.Shapes

// One fingertip with the trail it leaves, the same shape as in the logo.
Item {
    id: root
    property real tip: 13
    property point from: Qt.point(0, 0)  // where the glide began, relative to the fingertip
    property bool hollow: false

    readonly property real length: Math.hypot(from.x, from.y)

    Shape {
        visible: root.length > root.tip
        preferredRendererType: Shape.CurveRenderer
        rotation: Math.atan2(root.from.y, root.from.x) * 180 / Math.PI - 90
        transformOrigin: Item.TopLeft
        ShapePath {
            strokeWidth: -1
            fillGradient: LinearGradient {
                x1: 0; y1: 0; x2: 0; y2: root.length
                GradientStop { position: 0; color: Brand.coral }
                GradientStop { position: 1; color: "#00FF6A4D" }
            }
            startX: -root.tip; startY: 0
            PathLine { x: -root.tip * 0.25; y: root.length }
            PathLine { x: root.tip * 0.25; y: root.length }
            PathLine { x: root.tip; y: 0 }
            PathLine { x: -root.tip; y: 0 }
        }
    }
    Rectangle {
        width: root.tip * 2; height: width; radius: width / 2
        x: -root.tip; y: -root.tip
        color: Brand.coral
        Rectangle {
            anchors.centerIn: parent
            width: parent.width * 0.6; height: width; radius: width / 2
            color: root.hollow ? Brand.ink : Brand.cream
        }
    }
}
