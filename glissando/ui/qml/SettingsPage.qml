import QtCore
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    required property var backend
    title: "Settings"

    component Level: FormCard.AbstractFormDelegate {
        id: level
        required property string setting
        required property string name
        required property string about
        property alias from: slider.from
        property alias to: slider.to
        property alias stepSize: slider.stepSize
        required property real current
        property var show: v => v
        background: null
        focusPolicy: Qt.NoFocus
        contentItem: ColumnLayout {
            RowLayout {
                QQC2.Label { text: level.name; Layout.fillWidth: true }
                QQC2.Label { text: level.show(slider.value); opacity: 0.75 }
            }
            QQC2.Slider {
                id: slider
                Layout.fillWidth: true
                value: level.current
                // Save when let go, or at once for the keyboard.
                onPressedChanged: if (!pressed) save()
                onMoved: if (!pressed) save()
                function save() { if (value !== level.current) page.backend.setSetting(level.setting, Math.round(value * 100) / 100) }
                Accessible.name: level.name
            }
            QQC2.Label { text: level.about; font: Kirigami.Theme.smallFont; opacity: 0.75; Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
    }

    FormCard.FormHeader { title: "Feel" }
    FormCard.FormCard {
        Level {
            setting: "sensitivity"; name: "Gesture sensitivity"; about: "Higher means a shorter swipe is enough."
            from: 0.4; to: 2.5; stepSize: 0.1; current: page.backend.sensitivity; show: v => v.toFixed(1) + "×"
        }
        Level {
            setting: "hold_ms"; name: "Press and hold"; about: "How long fingers rest before the action runs."
            from: 200; to: 2000; stepSize: 50; current: page.backend.holdMs; show: v => (v / 1000).toFixed(2) + " s"
        }
        Level {
            setting: "edge_mm"; name: "Edge width"; about: "Above 8 mm the pointer may move a little while you slide along an edge."
            from: 3; to: 20; stepSize: 0.5; current: page.backend.edgeMm; show: v => v.toFixed(1) + " mm"
        }
    }

    FormCard.FormHeader { title: "Your setup" }
    FormCard.FormCard {
        FormCard.FormButtonDelegate {
            text: "Export to a file"; icon.name: "document-export-symbolic"
            enabled: page.backend.loadError === ""
            onClicked: exporter.open()
        }
        FormCard.FormDelegateSeparator {}
        FormCard.FormButtonDelegate {
            text: "Import from a file"; icon.name: "document-import-symbolic"
            description: "Replaces all gestures. You can undo it"
            onClicked: importer.open()
        }
        FormCard.FormDelegateSeparator {}
        FormCard.FormButtonDelegate {
            text: "Back to the starting setup"; icon.name: "edit-reset-symbolic"
            description: "Replaces all gestures. You can undo it"
            onClicked: page.backend.resetConfig()
        }
    }

    FormCard.FormHeader { title: "Checks" }
    FormCard.FormCard {
        Repeater {
            model: page.backend.health
            FormCard.FormTextDelegate {
                required property var modelData
                text: modelData.text
                description: modelData.ok ? "" : modelData.fix
                icon.name: modelData.ok ? "data-success" : "data-warning-symbolic"
                icon.color: modelData.ok ? Kirigami.Theme.positiveTextColor : Kirigami.Theme.neutralTextColor
                Accessible.name: text + (modelData.ok ? ": yes" : ": no. " + modelData.fix)
            }
        }
    }

    FormCard.FormHeader { title: "About" }
    FormCard.FormCard {
        Layout.bottomMargin: Kirigami.Units.gridUnit
        FormCard.FormTextDelegate {
            text: "Glissando " + page.backend.version
            description: "Touchpad gestures and settings for KDE Plasma. MIT license."
        }
        FormCard.FormLinkDelegate { text: "Website and source code"; url: "https://github.com/oabdallat/glissando" }
        FormCard.FormLinkDelegate { text: "Report a problem"; url: "https://github.com/oabdallat/glissando/issues" }
    }

    FileDialog {
        id: exporter
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        nameFilters: ["Glissando settings (*.json)"]
        selectedFile: StandardPaths.writableLocation(StandardPaths.DocumentsLocation) + "/glissando.json"
        onAccepted: page.backend.exportTo(selectedFile)
    }
    FileDialog {
        id: importer
        nameFilters: ["Glissando settings (*.json)"]
        onAccepted: {
            const commands = page.backend.inspect(selectedFile)
            if (commands === "error") return
            if (commands === "") return page.backend.importFrom(selectedFile)
            trust.commands = commands
            trust.file = selectedFile
            trust.open()
        }
    }
    Kirigami.PromptDialog {
        id: trust
        property string commands
        property url file
        title: "This file runs commands"
        subtitle: "Import it only if you know what these do:\n\n" + commands
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: Kirigami.Action {
            text: "Import"
            icon.name: "document-import-symbolic"
            onTriggered: { page.backend.importFrom(trust.file); trust.close() }
        }
    }
}
