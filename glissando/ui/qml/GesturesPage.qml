import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    required property var backend
    property int profile: 0
    property string tab: "3"
    property string shown: "swipe:3:up"
    property var rows: []
    readonly property var tabs: [
        { id: "2", text: "2 fingers" }, { id: "3", text: "3 fingers" }, { id: "4", text: "4 fingers" },
        { id: "5", text: "5 fingers" }, { id: "edges", text: "Edges" }
    ]
    title: "Gestures"

    function refresh() {
        if (profile >= backend.profiles.length) profile = 0
        rows = backend.slots(profile, tab)
        if (!rows.some(r => r.id === shown)) shown = rows[0].id
    }
    onProfileChanged: refresh()
    onTabChanged: refresh()
    Component.onCompleted: refresh()
    Connections {
        target: page.backend
        function onConfigChanged() { page.refresh() }
        function onDesktopsChanged() { page.refresh() }
        function onTriggered(slot, action) {
            last.text = page.backend.where(slot) + ": " + action
            clear.restart()
            pad.flash()
        }
    }
    Timer { id: clear; interval: 2500; onTriggered: last.text = "" }

    actions: [
        Kirigami.Action {
            text: "Presets"
            icon.name: "bookmarks-symbolic"
            onTriggered: presets.open()
        },
        Kirigami.Action {
            text: "Remove app"
            icon.name: "edit-delete-symbolic"
            visible: page.profile > 0
            onTriggered: { const gone = page.profile; page.profile = 0; page.backend.removeProfile(gone) }
        }
    ]

    ColumnLayout {
        anchors.fill: parent
        spacing: Kirigami.Units.largeSpacing

        Notices { backend: page.backend; Layout.fillWidth: true }

        Flow {  // where the gestures apply
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            Repeater {
                model: page.backend.profiles
                QQC2.Button {
                    required property var modelData
                    required property int index
                    text: modelData.name
                    icon.name: modelData.icon
                    checkable: true
                    checked: page.profile === index
                    onClicked: { page.profile = index; checked = Qt.binding(() => page.profile === index) }
                    Accessible.role: Accessible.RadioButton
                }
            }
            QQC2.Button {
                text: "Add app"
                icon.name: "list-add-symbolic"
                flat: true
                onClicked: appPicker.open()
                QQC2.ToolTip.text: "Give one app its own gestures"
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: Kirigami.Units.gridUnit

            ColumnLayout {
                Layout.preferredWidth: page.width * 0.42
                Layout.alignment: Qt.AlignTop
                spacing: Kirigami.Units.largeSpacing
                Pad {
                    id: pad
                    Layout.fillWidth: true
                    Layout.preferredHeight: width * padHeight / padWidth
                    readonly property var device: page.backend.touchpads[0]
                    padWidth: device && device.width > 0 ? device.width : 120
                    padHeight: device && device.height > 0 ? device.height : 75
                    edgeMm: page.backend.edgeMm
                    slot: page.shown
                    caption: page.backend.where(page.shown)
                }
                Kirigami.Heading {
                    level: 3
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: last.text !== "" ? last.text : page.backend.where(page.shown)
                    wrapMode: Text.Wrap
                    Accessible.role: Accessible.StaticText
                }
                QQC2.Label {
                    id: last
                    visible: false
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    opacity: 0.75
                    text: page.profile > 0
                        ? "Only while " + (page.backend.profiles[page.profile] ? page.backend.profiles[page.profile].name : "") + " is in front. Anything not set here works as it does everywhere else."
                        : page.backend.daemonRunning && page.backend.enabled ? "Try it on your touchpad. The frame lights up when a gesture is recognised." : ""
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: Kirigami.Units.smallSpacing
                QQC2.TabBar {
                    Layout.fillWidth: true
                    currentIndex: page.tabs.findIndex(t => t.id === page.tab)
                    Repeater {
                        model: page.tabs
                        QQC2.TabButton {
                            required property var modelData
                            text: modelData.text
                            onClicked: page.tab = modelData.id
                        }
                    }
                }
                QQC2.ScrollView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    QQC2.ScrollBar.horizontal.policy: QQC2.ScrollBar.AlwaysOff
                    ListView {
                        id: list
                        model: page.rows
                        spacing: Kirigami.Units.smallSpacing
                        clip: true
                        reuseItems: false
                        delegate: QQC2.ItemDelegate {
                            id: row
                            required property var modelData
                            width: ListView.view.width
                            padding: Kirigami.Units.largeSpacing
                            highlighted: false
                            onHoveredChanged: if (hovered) page.shown = modelData.id
                            onActiveFocusChanged: if (activeFocus) page.shown = modelData.id
                            onClicked: editor.edit(page.profile, modelData)
                            Accessible.name: modelData.label + ", " + (modelData.action || "not set") + (modelData.warning ? ". " + modelData.warning : "")
                            contentItem: RowLayout {
                                spacing: Kirigami.Units.largeSpacing
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    QQC2.Label { text: row.modelData.label; Layout.fillWidth: true; elide: Text.ElideRight }
                                    RowLayout {
                                        visible: row.modelData.warning !== ""
                                        spacing: Kirigami.Units.smallSpacing
                                        Kirigami.Icon {
                                            source: "data-warning-symbolic"
                                            color: Kirigami.Theme.neutralTextColor
                                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                                            Layout.preferredHeight: Kirigami.Units.iconSizes.small
                                        }
                                        QQC2.Label {
                                            text: row.modelData.warning
                                            font: Kirigami.Theme.smallFont
                                            color: Kirigami.Theme.neutralTextColor
                                            Layout.fillWidth: true
                                            wrapMode: Text.Wrap
                                        }
                                    }
                                }
                                Kirigami.Icon {
                                    visible: row.modelData.icon !== ""
                                    source: row.modelData.icon
                                    opacity: row.modelData.inherited ? 0.6 : 1
                                    Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                                    Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
                                }
                                QQC2.Label {
                                    text: row.modelData.action === "" ? "Not set" : row.modelData.action + (row.modelData.inherited ? " (everywhere)" : "")
                                    font.weight: row.modelData.set ? Font.DemiBold : Font.Normal
                                    opacity: row.modelData.set ? 1 : 0.7
                                    elide: Text.ElideRight
                                    Layout.maximumWidth: row.width * 0.5
                                }
                                QQC2.ToolButton {
                                    icon.name: "edit-clear-symbolic"
                                    text: "Remove this action"
                                    display: QQC2.AbstractButton.IconOnly
                                    opacity: row.modelData.set ? 1 : 0
                                    enabled: row.modelData.set
                                    onClicked: page.backend.removeBinding(page.profile, row.modelData.id)
                                    QQC2.ToolTip.text: text
                                    QQC2.ToolTip.visible: hovered
                                    QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    BindingDialog { id: editor; backend: page.backend }
    PickerDialog {
        id: appPicker
        title: "Give an app its own gestures"
        load: () => page.backend.apps().map(a => ({ key: a.id, label: a.name, icon: a.icon, section: "" }))
        onPicked: item => page.profile = page.backend.addProfile(item.key, item.label)
    }
    Kirigami.Dialog {
        id: presets
        title: "Presets"
        preferredWidth: Kirigami.Units.gridUnit * 32
        padding: Kirigami.Units.largeSpacing
        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            QQC2.Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "A preset replaces all gestures of “" + (page.backend.profiles[page.profile] ? page.backend.profiles[page.profile].name : "") + "”. You can undo it."
            }
            Repeater {
                model: page.backend.presets
                Kirigami.AbstractCard {
                    required property var modelData
                    Layout.fillWidth: true
                    contentItem: RowLayout {
                        spacing: Kirigami.Units.largeSpacing
                        ColumnLayout {
                            Layout.fillWidth: true
                            Kirigami.Heading { level: 3; text: modelData.name }
                            QQC2.Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: modelData.about }
                            QQC2.Label {
                                Layout.fillWidth: true; wrapMode: Text.Wrap
                                font: Kirigami.Theme.smallFont; opacity: 0.75
                                text: modelData.lines.join("  ·  ")
                            }
                        }
                        QQC2.Button {
                            text: "Use"
                            Accessible.name: "Use the preset " + modelData.name
                            onClicked: { page.backend.applyPreset(page.profile, modelData.name); presets.close() }
                        }
                    }
                }
            }
        }
    }
}
