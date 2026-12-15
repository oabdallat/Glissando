import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

// What needs the user's attention before gestures can work. Empty when all is well.
ColumnLayout {
    id: root
    required property var backend
    readonly property var access: backend.health.find(h => h.text.includes("may read"))
    readonly property bool pad: backend.health.length === 0 || backend.health[0].ok
    spacing: Kirigami.Units.smallSpacing

    Kirigami.PromptDialog {
        id: takeOver
        property string losses
        title: "Not everything can be taken over"
        subtitle: "These Fusuma gestures would stop working:\n\n" + losses + "\n\nYou can set them up in Glissando yourself."
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: Kirigami.Action {
            text: "Switch Fusuma off anyway"
            icon.name: "document-import-symbolic"
            onTriggered: { takeOver.close(); root.backend.importFusuma() }
        }
    }

    Kirigami.InlineMessage {
        Layout.fillWidth: true
        type: Kirigami.MessageType.Error
        visible: root.backend.loadError !== ""
        text: "Your gesture settings cannot be read: " + root.backend.loadError + ". The running gestures were kept."
        actions: Kirigami.Action {
            text: "Start over"
            icon.name: "edit-reset-symbolic"
            onTriggered: root.backend.resetConfig()
        }
    }
    Kirigami.InlineMessage {
        Layout.fillWidth: true
        type: Kirigami.MessageType.Warning
        visible: !root.pad
        text: "No touchpad is connected."
    }
    Kirigami.InlineMessage {
        Layout.fillWidth: true
        type: Kirigami.MessageType.Warning
        visible: root.pad && !!root.access && !root.access.ok
        text: "Glissando may not read the touchpad yet. If you have just installed it, log out and in again."
    }
    Kirigami.InlineMessage {
        Layout.fillWidth: true
        type: Kirigami.MessageType.Information
        visible: root.backend.fusumaRunning
        text: "Fusuma is handling gestures too, so each swipe would count twice. Glissando can take over its gestures and switch it off."
        actions: Kirigami.Action {
            text: "Take over"
            icon.name: "document-import-symbolic"
            onTriggered: {
                const losses = root.backend.fusumaLosses()
                if (losses === "error") return
                if (losses === "") return root.backend.importFusuma()
                takeOver.losses = losses
                takeOver.open()
            }
        }
    }
    Kirigami.InlineMessage {
        Layout.fillWidth: true
        type: Kirigami.MessageType.Information
        visible: !root.backend.daemonRunning && root.backend.loadError === ""
        text: "Gestures are not running yet."
        actions: Kirigami.Action {
            text: "Turn on now and at login"
            icon.name: "media-playback-start-symbolic"
            onTriggered: root.backend.startService()
        }
    }
}
