import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// Choose what one gesture does.
Kirigami.Dialog {
    id: root
    required property var backend
    property int profile: 0
    property var row: ({ id: "", label: "", moving: false, warning: "" })
    property string type: ""
    property var draft: ({})
    readonly property var action: backend.actions.find(a => a.type === type) ?? null
    readonly property bool ready: type === "none" || (action !== null && action.fields.every(f => {
        const value = root.draft[f]
        return f === "step" || (value !== undefined && String(value).trim() !== "" && (f !== "keys" || root.backend.checkKeys(value) === ""))
    }))

    function edit(index, slot) {
        profile = index
        row = slot
        draft = slot.binding ? JSON.parse(slot.binding) : {}
        type = draft.type ?? ""
        search.text = ""
        open()
        list.currentIndex = Math.max(0, list.model.findIndex(a => a.type === type))
        list.positionViewAtIndex(list.currentIndex, ListView.Center)
        search.forceActiveFocus()
    }
    function change(values) { draft = Object.assign({}, draft, values) }
    function choose(kind) {
        if (kind === type) return
        const a = backend.actions.find(x => x.type === kind)
        type = kind
        draft = { repeat: !!a && a.repeats && row.moving, step: 2, every: a && a.fields.includes("step") ? 3 : 10 }
    }
    function asJson() {
        const out = { type: type }
        for (const f of action ? action.fields : []) out[f] = draft[f] ?? 2
        if (draft.label && (type === "app" || type === "kde")) out.label = draft.label
        if (type !== "none" && row.moving && draft.repeat) { out.repeat = true; out.every = draft.every ?? 10 }
        return JSON.stringify(out)
    }

    title: backend.where(row.id || "tap:4")
    preferredWidth: Kirigami.Units.gridUnit * 42
    preferredHeight: Kirigami.Units.gridUnit * 30
    padding: Kirigami.Units.largeSpacing
    standardButtons: Kirigami.Dialog.NoButton
    customFooterActions: [
        Kirigami.Action {
            text: "Try it"
            icon.name: "media-playback-start-symbolic"
            enabled: root.ready && root.type !== "none"
            onTriggered: root.backend.tryBinding(root.asJson())
        },
        Kirigami.Action {
            text: "Cancel"
            icon.name: "dialog-cancel-symbolic"
            onTriggered: root.close()
        },
        Kirigami.Action {
            text: "Save"
            icon.name: "dialog-ok-apply-symbolic"
            enabled: root.ready
            onTriggered: if (root.backend.setBinding(root.profile, root.row.id, root.asJson())) root.close()
        }
    ]

    RowLayout {
        spacing: Kirigami.Units.gridUnit
        ColumnLayout {
            Layout.preferredWidth: Kirigami.Units.gridUnit * 17
            Layout.fillHeight: true
            Kirigami.SearchField {
                id: search
                autoAccept: false
                Layout.fillWidth: true
                Keys.onDownPressed: list.forceActiveFocus()
                onAccepted: if (text !== "" && list.count) root.choose(list.model[0].type)
            }
            QQC2.ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredHeight: Kirigami.Units.gridUnit * 22
                ListView {
                    id: list
                    clip: true
                    model: {
                        const wanted = search.text.toLowerCase()
                        const all = root.backend.actions.filter(a => (a.label + " " + a.group).toLowerCase().includes(wanted))
                        // In an app profile, "do nothing" switches off what works everywhere.
                        return root.profile > 0 && "do nothing".includes(wanted)
                            ? [{ type: "none", label: "Do nothing", group: "This app", icon: "action-unavailable-symbolic" }].concat(all) : all
                    }
                    delegate: Column {
                        id: entry
                        required property var modelData
                        required property int index
                        width: ListView.view.width
                        Keys.onSpacePressed: root.choose(modelData.type)
                        Keys.onReturnPressed: root.choose(modelData.type)
                        Kirigami.ListSectionHeader {
                            width: parent.width
                            text: entry.modelData.group
                            visible: entry.index === 0 || list.model[entry.index - 1]?.group !== text
                        }
                        QQC2.RadioDelegate {
                            width: parent.width
                            text: entry.modelData.label
                            icon.name: entry.modelData.icon
                            checked: root.type === entry.modelData.type
                            highlighted: entry.ListView.isCurrentItem && list.activeFocus
                            onClicked: {
                                root.choose(entry.modelData.type)
                                checked = Qt.binding(() => root.type === entry.modelData.type)
                            }
                        }
                    }
                }
            }
        }
        Kirigami.Separator { Layout.fillHeight: true }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: Kirigami.Units.gridUnit * 20
            Layout.alignment: Qt.AlignTop
            spacing: Kirigami.Units.largeSpacing

            Kirigami.Heading {
                level: 2
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: root.type === "" ? "Choose an action" : root.type === "none" ? "Do nothing in this app" : root.action.label
            }
            Kirigami.InlineMessage {
                Layout.fillWidth: true
                type: Kirigami.MessageType.Warning
                visible: root.type !== "" && root.type !== "none" && text !== ""
                text: root.row.conflict ?? ""
            }

            ColumnLayout {
                visible: root.action !== null && root.action.fields.includes("step")
                Layout.fillWidth: true
                QQC2.Label { text: "Change by " + (root.draft.step ?? 2) + "% each time" }
                QQC2.Slider {
                    Layout.fillWidth: true
                    from: 1; to: 25; stepSize: 1
                    value: root.draft.step ?? 2
                    onMoved: root.change({ step: value })
                    Accessible.name: "Percent per step"
                }
            }

            ColumnLayout {
                visible: root.type === "keys"
                Layout.fillWidth: true
                QQC2.Label { text: "Keys to press"; Accessible.ignored: true }
                QQC2.TextField {
                    id: keys
                    Layout.fillWidth: true
                    text: root.draft.keys ?? ""
                    placeholderText: record.checked ? "Press the keys now" : "For example Ctrl+Shift+T"
                    readOnly: record.checked
                    onTextEdited: root.change({ keys: text })
                    Accessible.name: "Keys to press"
                    Keys.priority: Keys.BeforeItem
                    Keys.onShortcutOverride: event => event.accepted = record.checked
                    Keys.onPressed: event => {
                        if (!record.checked) return
                        event.accepted = true
                        const name = root.backend.keyText(event.key, event.modifiers)
                        if (name !== "") { root.change({ keys: name }); record.checked = false }
                    }
                }
                QQC2.Button {
                    id: record
                    text: checked ? "Waiting for keys" : "Record"
                    icon.name: "media-record-symbolic"
                    checkable: true
                    onToggled: if (checked) keys.forceActiveFocus()
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    visible: (root.draft.keys ?? "") !== "" && root.backend.checkKeys(root.draft.keys) !== ""
                    color: Kirigami.Theme.negativeTextColor
                    text: "This will not work: " + root.backend.checkKeys(root.draft.keys ?? "")
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    opacity: 0.75
                    text: "KDE asks once whether Glissando may press keys. Combinations KDE itself uses, such as Alt+Tab, have to be typed instead of recorded."
                }
            }

            ColumnLayout {
                visible: root.type === "app" || root.type === "kde"
                Layout.fillWidth: true
                QQC2.Button {
                    Layout.fillWidth: true
                    text: root.draft.label ?? root.draft.app ?? root.draft.action ?? (root.type === "app" ? "Choose an app" : "Choose a shortcut")
                    icon.name: root.type === "app" ? "applications-all-symbolic" : "plasma-symbolic"
                    onClicked: root.type === "app" ? apps.open() : shortcuts.open()
                }
                QQC2.Label {
                    visible: root.type === "kde"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    opacity: 0.75
                    text: "Everything in System Settings under Shortcuts works, even without a key assigned."
                }
            }

            ColumnLayout {
                visible: root.type === "command"
                Layout.fillWidth: true
                QQC2.Label { text: "Command"; Accessible.ignored: true }
                QQC2.TextField {
                    Layout.fillWidth: true
                    font.family: "monospace"
                    text: root.draft.command ?? ""
                    placeholderText: "notify-send Hello"
                    onTextEdited: root.change({ command: text })
                    Accessible.name: "Command"
                }
                QQC2.Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    opacity: 0.75
                    text: "Runs in your shell with your permissions."
                }
            }

            ColumnLayout {
                visible: root.type !== "" && root.type !== "none" && root.row.moving
                Layout.fillWidth: true
                QQC2.Switch {
                    text: "Repeat while the fingers keep moving"
                    checked: root.draft.repeat ?? false
                    onToggled: root.change({ repeat: checked })
                }
                QQC2.Label {
                    visible: root.draft.repeat ?? false
                    text: root.row.id.startsWith("pinch") || root.row.id.startsWith("rotate")
                        ? "Spacing: " + (root.draft.every ?? 10) + " (lower repeats faster)" : "Again every " + (root.draft.every ?? 10) + " mm"
                }
                QQC2.Slider {
                    visible: root.draft.repeat ?? false
                    Layout.fillWidth: true
                    from: 1; to: 40; stepSize: 1
                    value: root.draft.every ?? 10
                    onMoved: root.change({ every: value })
                    Accessible.name: "Distance between repeats"
                }
            }
        }
    }

    PickerDialog {
        id: apps
        title: "Choose an app"
        load: () => root.backend.apps().map(a => ({ key: a.id, label: a.name, icon: a.icon, section: "" }))
        onPicked: item => root.change({ app: item.key, label: item.label })
    }
    PickerDialog {
        id: shortcuts
        title: "Choose a KDE shortcut"
        load: () => root.backend.kdeShortcuts().map(s => ({ key: s.action, component: s.component, label: s.label, icon: "", section: s.group }))
        onPicked: item => root.change({ component: item.component, action: item.key, label: item.label })
    }
}
