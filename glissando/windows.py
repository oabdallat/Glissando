"""Tells which app is in front, through a tiny KWin script. Only loaded when an app profile exists."""

import logging
import os
import tempfile

from gi.repository import Gio, GLib

from . import DAEMON_NAME, DAEMON_PATH

log = logging.getLogger(__name__)
PLUGIN = "glissando-active-app"
SCRIPT = f"""
function report(w) {{
    callDBus("{DAEMON_NAME}", "{DAEMON_PATH}", "{DAEMON_NAME}", "SetActiveApp",
             w ? String(w.desktopFileName || w.resourceClass || "") : "");
}}
workspace.windowActivated.connect(report);
report(workspace.activeWindow);
"""


class ActiveApp:
    def __init__(self, bus: Gio.DBusConnection):
        self.bus = bus
        self.wanted = False
        self.app = ""
        # KWin forgets the script when it restarts.
        Gio.bus_watch_name_on_connection(bus, "org.kde.KWin", Gio.BusNameWatcherFlags.NONE,
                                         lambda *_: self.wanted and self._load(), None)

    def want(self, wanted: bool):
        if wanted != self.wanted:
            self.wanted = wanted
            self._load() if wanted else self.unload()

    def unload(self):
        self.app = ""
        self._kwin("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (PLUGIN,)))

    def _kwin(self, path, interface, method, args=None):
        try:
            return self.bus.call_sync("org.kde.KWin", path, interface, method, args, None,
                                      Gio.DBusCallFlags.NONE, 2000, None).unpack()
        except GLib.Error as e:
            log.warning("KWin %s failed: %s", method, e.message)
            return None

    def _load(self):
        self.unload()
        # XDG_RUNTIME_DIR is private to the user, so nobody else can swap the file before KWin reads it.
        fd, path = tempfile.mkstemp(suffix=".js", prefix="glissando-", dir=os.environ.get("XDG_RUNTIME_DIR"))
        try:
            with os.fdopen(fd, "w") as f:
                f.write(SCRIPT)
            loaded = self._kwin("/Scripting", "org.kde.kwin.Scripting", "loadScript", GLib.Variant("(ss)", (path, PLUGIN)))
            if loaded and loaded[0] >= 0:
                self._kwin(f"/Scripting/Script{loaded[0]}", "org.kde.kwin.Script", "run")
        finally:
            os.unlink(path)
