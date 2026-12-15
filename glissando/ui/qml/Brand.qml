pragma Singleton
import QtQuick

// The touchpad always looks like the logo, in light and dark themes. Everything else follows the system.
QtObject {
    readonly property color ink: "#1B2033"
    readonly property color inkRaised: "#2A3149"
    readonly property color line: "#46506F"
    readonly property color coral: "#FF6A4D"
    readonly property color cream: "#FFF3EA"
    readonly property color quiet: "#A9B2CC"
}
