import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.ScrollablePage {
    id: page
    required property var backend
    property var log: []
    title: "Live view"

    Component.onCompleted: backend.setLive(true)
    Component.onDestruction: backend.setLive(false)
    Connections {
        target: page.backend
        function onTriggered(slot, action) {
            pad.flash()
            page.log = [{ where: page.backend.where(slot), action: action, time: Qt.formatTime(new Date(), "hh:mm:ss") }].concat(page.log).slice(0, 8)
        }
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        Notices { backend: page.backend; Layout.fillWidth: true }
        Kirigami.PlaceholderMessage {
            Layout.fillWidth: true
            Layout.topMargin: Kirigami.Units.gridUnit * 4
            visible: page.backend.liveWidth === 0
            icon.name: "input-touchpad-symbolic"
            text: "The touchpad cannot be read"
            explanation: "Open Settings to see what is missing."
        }
        Pad {
            id: pad
            visible: page.backend.liveWidth > 0
            Layout.alignment: Qt.AlignHCenter
            Layout.fillWidth: true
            Layout.maximumWidth: Kirigami.Units.gridUnit * 38
            Layout.preferredHeight: width * padHeight / padWidth
            padWidth: page.backend.liveWidth || 120
            padHeight: page.backend.liveHeight || 75
            contacts: page.backend.contacts
            caption: "The fingers on your touchpad"
        }
        QQC2.Label {
            visible: page.backend.liveWidth > 0
            Layout.alignment: Qt.AlignHCenter
            readonly property int count: page.backend.contacts.length
            text: (count === 0 ? "Touch your touchpad" : count === 1 ? "1 finger" : count + " fingers")
                + "  ·  " + page.backend.liveWidth.toFixed(0) + " × " + page.backend.liveHeight.toFixed(0) + " mm"
        }
        Kirigami.Heading { level: 3; text: "Recognised gestures"; Layout.topMargin: Kirigami.Units.largeSpacing }
        QQC2.Label {
            visible: page.log.length === 0
            opacity: 0.75
            text: page.backend.daemonRunning ? "Gestures you have set up appear here." : "Turn gestures on to see them here."
        }
        Repeater {
            model: page.log
            RowLayout {
                required property var modelData
                spacing: Kirigami.Units.largeSpacing
                QQC2.Label { text: modelData.time; opacity: 0.75; font.features: ({ "tnum": 1 }) }
                QQC2.Label { text: modelData.where; Layout.fillWidth: true }
                QQC2.Label { text: modelData.action; font.weight: Font.DemiBold }
            }
        }
    }
}
