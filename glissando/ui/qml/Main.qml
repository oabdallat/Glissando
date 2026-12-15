import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    required property var backend

    title: "Glissando"
    width: Kirigami.Units.gridUnit * 60
    height: Kirigami.Units.gridUnit * 42
    minimumWidth: Kirigami.Units.gridUnit * 44
    minimumHeight: Kirigami.Units.gridUnit * 30
    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.ToolBar
    pageStack.columnView.columnResizeMode: Kirigami.ColumnView.SingleColumn

    property string current: "Gestures"
    readonly property var places: [
        { name: "Gestures", icon: "input-touchpad-symbolic", page: "GesturesPage.qml" },
        { name: "Touchpad", icon: "input-mouse-symbolic", page: "TouchpadPage.qml" },
        { name: "Live view", icon: "view-visible-symbolic", page: "LivePage.qml" },
        { name: "Settings", icon: "settings-configure-symbolic", page: "SettingsPage.qml" }
    ]
    function go(name) {
        if (name === current && pageStack.depth > 0) return
        const place = places.find(p => p.name === name)
        current = name
        pageStack.clear()
        pageStack.push(Qt.resolvedUrl(place.page), { backend: backend })
    }
    Component.onCompleted: { go("Gestures"); backend.refreshHealth() }
    onActiveChanged: if (active) backend.refreshHealth()

    Connections {
        target: root.backend
        function onMessage(text, undoable) {
            if (undoable) root.showPassiveNotification(text, "long", "Undo", () => root.backend.undo())
            else root.showPassiveNotification(text, "long")
        }
    }
    Instantiator {
        model: root.places
        Shortcut {
            required property var modelData
            required property int index
            sequence: "Ctrl+" + (index + 1)
            onActivated: root.go(modelData.name)
        }
        onObjectAdded: {}
    }
    Shortcut { sequences: [StandardKey.Quit]; onActivated: Qt.quit() }

    globalDrawer: Kirigami.OverlayDrawer {
        edge: Qt.application.layoutDirection === Qt.RightToLeft ? Qt.RightEdge : Qt.LeftEdge
        modal: false
        collapsible: false
        handleVisible: false
        drawerOpen: true
        width: Kirigami.Units.gridUnit * 12
        Kirigami.Theme.colorSet: Kirigami.Theme.Window
        leftPadding: 0; rightPadding: 0; topPadding: 0; bottomPadding: 0

        contentItem: ColumnLayout {
            spacing: 0
            RowLayout {
                Layout.margins: Kirigami.Units.largeSpacing * 1.5
                spacing: Kirigami.Units.largeSpacing
                Image {
                    source: "logo.svg"
                    sourceSize: Qt.size(96, 96)
                    Layout.preferredWidth: Kirigami.Units.iconSizes.large
                    Layout.preferredHeight: Kirigami.Units.iconSizes.large
                    Accessible.ignored: true
                }
                Kirigami.Heading { text: "Glissando"; level: 2; font.weight: Font.DemiBold }
            }
            Repeater {
                model: root.places
                QQC2.ItemDelegate {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.leftMargin: Kirigami.Units.smallSpacing
                    Layout.rightMargin: Kirigami.Units.smallSpacing
                    text: modelData.name
                    icon.name: modelData.icon
                    highlighted: root.current === modelData.name
                    onClicked: root.go(modelData.name)
                    Accessible.role: Accessible.PageTab
                    Accessible.selected: highlighted
                }
            }
            Item { Layout.fillHeight: true }
            Kirigami.Separator { Layout.fillWidth: true }
            QQC2.Switch {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                text: "Gestures on"
                checked: root.backend.enabled && root.backend.daemonRunning
                enabled: root.backend.loadError === ""
                onToggled: {
                    root.backend.setSetting("enabled", checked)
                    if (checked && !root.backend.daemonRunning) root.backend.startService()
                    checked = Qt.binding(() => root.backend.enabled && root.backend.daemonRunning)
                }
            }
        }
    }
}
