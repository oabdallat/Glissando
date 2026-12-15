import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// A searchable list. `load()` returns [{key, label, icon, section}] when the dialog opens.
Kirigami.Dialog {
    id: root
    property var load: () => []
    property var items: []
    signal picked(var item)

    preferredWidth: Kirigami.Units.gridUnit * 26
    preferredHeight: Kirigami.Units.gridUnit * 28
    padding: 0
    onOpened: { items = load(); search.text = ""; search.forceActiveFocus() }

    readonly property var found: {
        const words = search.text.toLowerCase().split(/\s+/)
        return items.filter(i => words.every(w => (i.label + " " + i.section).toLowerCase().includes(w)))
    }
    function choose(item) { root.close(); root.picked(item) }

    header: ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        Kirigami.Heading {
            level: 2
            text: root.title
            Layout.fillWidth: true
            Layout.topMargin: Kirigami.Units.largeSpacing
            Layout.leftMargin: Kirigami.Units.largeSpacing
        }
        Kirigami.SearchField {
            id: search
            autoAccept: false
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.largeSpacing
            Layout.topMargin: 0
            Keys.onDownPressed: { list.forceActiveFocus(); list.currentIndex = 0 }
            onAccepted: if (text !== "" && root.found.length) root.choose(root.found[0])
        }
    }
    ListView {
        id: list
        implicitHeight: Kirigami.Units.gridUnit * 24
        clip: true
        model: root.found
        currentIndex: -1
        delegate: Column {
            id: entry
            required property var modelData
            required property int index
            width: ListView.view.width
            Keys.onReturnPressed: root.choose(modelData)
            Kirigami.ListSectionHeader {
                width: parent.width
                text: entry.modelData.section
                visible: text !== "" && (entry.index === 0 || root.found[entry.index - 1]?.section !== text)
            }
            QQC2.ItemDelegate {
                width: parent.width
                text: entry.modelData.label
                icon.name: entry.modelData.icon
                highlighted: entry.ListView.isCurrentItem && list.activeFocus
                onClicked: root.choose(entry.modelData)
            }
        }
        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: list.count === 0
            text: "Nothing matches"
        }
    }
}
