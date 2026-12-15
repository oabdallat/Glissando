import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

FormCard.FormCardPage {
    id: page
    required property var backend
    property int which: 0
    readonly property var pad: backend.touchpads[Math.min(which, backend.touchpads.length - 1)] ?? null
    title: "Touchpad"

    function set(name, value) { backend.setTouchpad(pad.id, name, value) }

    Component.onDestruction: backend?.settleOff(false)

    actions: Kirigami.Action {
        text: "Defaults"
        icon.name: "edit-undo-symbolic"
        enabled: page.pad !== null
        onTriggered: reset.open()
    }

    component Toggle: FormCard.FormSwitchDelegate {
        required property string setting
        visible: page.pad !== null && page.pad.can[setting]
        checked: page.pad !== null && !!page.pad[setting]
        onToggled: {
            page.set(setting, checked)
            checked = Qt.binding(() => page.pad !== null && !!page.pad[setting])
        }
    }
    component Choice: FormCard.FormRadioDelegate {
        required property string setting
        visible: page.pad !== null && page.pad.can[setting]
        checked: page.pad !== null && !!page.pad[setting]
        onClicked: {
            page.set(setting, true)
            checked = Qt.binding(() => page.pad !== null && !!page.pad[setting])
        }
    }
    component Level: FormCard.AbstractFormDelegate {
        id: level
        required property string setting
        required property string name
        property string low: ""
        property string high: ""
        property alias from: slider.from
        property alias to: slider.to
        property var show: v => v.toFixed(1)
        visible: page.pad !== null && page.pad.can[setting]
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
                stepSize: 0.1
                value: page.pad !== null ? page.pad[level.setting] : 0
                onMoved: page.set(level.setting, Math.round(value * 10) / 10)
                Accessible.name: level.name
            }
            RowLayout {
                QQC2.Label { text: level.low; font: Kirigami.Theme.smallFont; opacity: 0.75; Layout.fillWidth: true }
                QQC2.Label { text: level.high; font: Kirigami.Theme.smallFont; opacity: 0.75 }
            }
        }
    }

    Kirigami.PlaceholderMessage {
        Layout.fillWidth: true
        Layout.topMargin: Kirigami.Units.gridUnit * 6
        visible: page.pad === null
        icon.name: "input-touchpad-symbolic"
        text: "No touchpad found"
        explanation: "These settings come from KDE's window manager, KWin, on a Wayland session."
    }

    FormCard.FormCard {
        Layout.topMargin: Kirigami.Units.largeSpacing
        visible: page.backend.touchpads.length > 1
        FormCard.FormComboBoxDelegate {
            text: "Touchpad"
            model: page.backend.touchpads.map(t => t.name)
            currentIndex: page.which
            onActivated: index => page.which = index
        }
    }

    FormCard.FormHeader { title: page.pad ? page.pad.name : ""; visible: page.pad !== null }
    FormCard.FormCard {
        visible: page.pad !== null
        FormCard.FormSwitchDelegate {
            text: "Touchpad on"
            visible: page.pad !== null && page.pad.can["enabled"]
            checked: page.pad !== null && !!page.pad["enabled"]
            onToggled: {
                if (checked) page.set("enabled", true)
                else { page.backend.switchOff(page.pad.id); keepOff.start() }
                checked = Qt.binding(() => page.pad !== null && !!page.pad["enabled"])
            }
        }
        Toggle { setting: "disableEventsOnExternalMouse"; text: "Turn off while a mouse is connected" }
        Toggle { setting: "disableWhileTyping"; text: "Ignore while typing"; description: "Stops your palm from moving the pointer" }
        Toggle { setting: "leftHanded"; text: "Left-handed"; description: "Swaps the left and right button" }
    }

    FormCard.FormHeader { title: "Pointer"; visible: page.pad !== null }
    FormCard.FormCard {
        visible: page.pad !== null
        Level { setting: "pointerAcceleration"; name: "Speed"; from: -1; to: 1; low: "Slow"; high: "Fast"; show: v => (v > 0 ? "+" : "") + v.toFixed(1) }
        Choice { setting: "pointerAccelerationProfileAdaptive"; text: "Adaptive"; description: "Quick movements travel further" }
        Choice { setting: "pointerAccelerationProfileFlat"; text: "Flat"; description: "The pointer always moves the same distance as your finger" }
    }

    FormCard.FormHeader { title: "Tapping"; visible: page.pad !== null && page.pad.can["tapToClick"] }
    FormCard.FormCard {
        visible: page.pad !== null && page.pad.can["tapToClick"]
        Toggle { setting: "tapToClick"; text: "Tap to click" }
        Toggle { setting: "tapAndDrag"; text: "Tap and drag"; description: "Tap, then touch again and move to drag"; enabled: page.pad !== null && !!page.pad["tapToClick"] }
        Toggle { setting: "tapDragLock"; text: "Keep dragging after lifting"; description: "Lift briefly to reposition. Tap to drop"; enabled: page.pad !== null && !!page.pad["tapToClick"] && !!page.pad["tapAndDrag"] }
        Toggle { setting: "lmrTapButtonMap"; text: "Two fingers for middle click"; description: "Three fingers then right-click, instead of the other way around"; enabled: page.pad !== null && !!page.pad["tapToClick"] }
    }

    FormCard.FormHeader { title: "Scrolling"; visible: page.pad !== null }
    FormCard.FormCard {
        visible: page.pad !== null
        Choice { setting: "scrollTwoFinger"; text: "With two fingers" }
        Choice { setting: "scrollEdge"; text: "Along the right edge"; description: "Gets in the way of Glissando's right edge slider" }
        Toggle { setting: "naturalScroll"; text: "Natural scrolling"; description: "The page follows your fingers, as on a phone" }
        Level { setting: "scrollFactor"; name: "Scroll speed"; from: 0.1; to: 5; low: "Slow"; high: "Fast"; show: v => v.toFixed(1) + "×" }
    }

    FormCard.FormHeader { title: "Clicking"; visible: page.pad !== null && page.pad.can["clickMethodAreas"] }
    FormCard.FormCard {
        Layout.bottomMargin: Kirigami.Units.gridUnit
        visible: page.pad !== null && page.pad.can["clickMethodAreas"]
        Choice { setting: "clickMethodAreas"; text: "By area"; description: "Press the bottom right corner to right-click" }
        Choice { setting: "clickMethodClickfinger"; text: "By number of fingers"; description: "Press with two fingers to right-click, three to middle-click" }
        Toggle { setting: "middleEmulation"; text: "Left and right together is a middle click" }
    }

    Kirigami.PromptDialog {
        id: reset
        title: "Restore the defaults?"
        subtitle: "All settings on this page go back to what KDE uses for this touchpad. Your gestures stay."
        standardButtons: Kirigami.Dialog.Cancel
        customFooterActions: Kirigami.Action {
            text: "Restore"
            icon.name: "edit-undo-symbolic"
            onTriggered: { page.backend.resetTouchpad(page.pad.id); reset.close() }
        }
    }
    Kirigami.PromptDialog {  // without a mouse, a switched-off touchpad cannot be switched on again
        id: keepOff
        property int seconds: 15
        function start() { seconds = 15; open() }
        title: "Keep the touchpad off?"
        subtitle: "It turns back on in " + seconds + " seconds. Press Enter to keep it off, or Esc to turn it on now."
        standardButtons: Kirigami.Dialog.NoButton
        property bool keep: false
        onOpened: { keep = false; keepButton.forceActiveFocus() }
        onClosed: page.backend.settleOff(keep)
        footer: RowLayout {
            Item { Layout.fillWidth: true }
            QQC2.Button {
                id: keepButton
                Layout.margins: Kirigami.Units.largeSpacing
                text: "Keep it off"
                onClicked: { keepOff.keep = true; keepOff.close() }
                Keys.onReturnPressed: clicked()
                Keys.onEnterPressed: clicked()
            }
        }
        Timer {
            running: keepOff.visible; interval: 1000; repeat: true
            onTriggered: if (--keepOff.seconds <= 0) keepOff.close()
        }
    }
}
