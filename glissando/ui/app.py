"""Opens the window, or brings the one that is already open to the front."""

import os
import signal
import sys
from pathlib import Path

from gi.repository import Gio, GLib
from PySide6.QtCore import QAbstractEventDispatcher, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

from .. import APP_ID, __version__
from .backend import Backend

PATH = "/" + APP_ID.replace(".", "/")
INTERFACE = f'<node><interface name="{APP_ID}"><method name="Activate"><arg type="s" direction="in"/></method></interface></node>'


def _already_open(bus) -> bool:
    owner = bus.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "RequestName",
                          GLib.Variant("(su)", (APP_ID, 4)), None, Gio.DBusCallFlags.NONE, -1, None).unpack()[0]
    if owner == 1:
        return False
    bus.call_sync(APP_ID, PATH, APP_ID, "Activate", GLib.Variant("(s)", (os.environ.get("XDG_ACTIVATION_TOKEN", ""),)),
                  None, Gio.DBusCallFlags.NONE, 3000, None)
    return True


def create(bus):
    """The engine and backend, separate from `main` so the tests can load the real interface."""
    here = Path(__file__).parent
    backend = Backend(bus)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"backend": backend})
    engine.load(here / "qml" / "Main.qml")
    return engine, backend


def application():
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE"):
        QQuickStyle.setStyle("org.kde.desktop")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("glissando")
    app.setApplicationDisplayName("Glissando")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(APP_ID)
    logo = Path(__file__).parent / "qml" / "logo.svg"
    app.setWindowIcon(QIcon.fromTheme(APP_ID, QIcon(str(logo))))
    # Gio signals need the GLib main loop. Qt uses it on every major distribution, but not in all builds.
    if "glib" not in QAbstractEventDispatcher.instance().metaObject().className().lower():
        app.pump = QTimer(app, interval=20)
        app.pump.timeout.connect(lambda: GLib.MainContext.default().iteration(False))
        app.pump.start()
    return app


def main() -> int:
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    if _already_open(bus):
        return 0
    app = application()
    engine, backend = create(bus)
    if not engine.rootObjects():
        print("glissando: the window could not be opened. Are Kirigami and Kirigami Addons installed?", file=sys.stderr)
        return 1
    window = engine.rootObjects()[0]

    def activate(_bus, _sender, _path, _interface, _method, args, invocation):
        if token := args.unpack()[0]:
            os.environ["XDG_ACTIVATION_TOKEN"] = token
        window.show()
        window.raise_()
        window.requestActivate()
        invocation.return_value(None)

    bus.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(INTERFACE).interfaces[0], activate, None, None)
    for number in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, number, lambda: app.quit() or GLib.SOURCE_REMOVE)
    code = app.exec()
    backend.settleOff(False)  # closed before confirming: do not leave someone without a touchpad
    del engine  # before the backend it reads from
    return code
