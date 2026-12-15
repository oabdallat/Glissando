"""The background service: reads touchpads, recognises gestures, runs their actions."""

import json
import logging
import signal
import time

from gi.repository import Gio, GLib

from . import DAEMON_NAME, DAEMON_PATH, __version__, config, evdev, kwin, libinput
from .actions import ACTIONS, Runner, describe
from .keyboard import Keyboard
from .recognizer import ContactRecognizer, GestureRecognizer
from .windows import ActiveApp

log = logging.getLogger(__name__)
INTERFACE = f"""
<node><interface name="{DAEMON_NAME}">
  <property name="Version" type="s" access="read"/>
  <property name="Touchpads" type="as" access="read"/>
  <property name="ConfigError" type="s" access="read"/>
  <method name="SetActiveApp"><arg type="s" direction="in"/></method>
  <method name="Run"><arg type="s" direction="in" name="binding_json"/></method>
  <signal name="Triggered"><arg type="s" name="slot"/><arg type="s" name="action"/></signal>
</interface></node>"""


class Pad:
    """One touchpad: libinput gestures plus raw contacts."""

    def __init__(self, daemon, name, sysname):
        self.name = name

        def lookup(slot):
            binding = daemon.lookup(slot)
            return None if binding and daemon.is_off(sysname) else binding

        self.gestures = GestureRecognizer(lookup, daemon.fire, lambda: daemon.config, daemon.schedule)
        self.reader = self.contacts = None
        self._source = 0
        try:
            self.reader = evdev.ContactReader(f"/dev/input/{sysname}")
        except OSError as e:
            log.warning("%s: no edge slides or finger taps: %s", name, e)
            return
        self.contacts = ContactRecognizer(
            self.reader.width, self.reader.height, lookup, daemon.fire, lambda: daemon.config)
        self._source = GLib.unix_fd_add_full(
            GLib.PRIORITY_DEFAULT, self.reader.fd, GLib.IOCondition.IN | GLib.IOCondition.HUP | GLib.IOCondition.ERR, self._ready)

    def _ready(self, _fd, _condition):
        try:
            for item in self.reader.read():
                if item[0] == "click":
                    self.contacts.cancel()
                else:
                    self.contacts.frame(*item[1:])
        except OSError:  # unplugged
            self._source = 0
            self.reader.close()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def close(self):
        self.gestures.stop()
        if self._source:
            GLib.source_remove(self._source)
            self._source = 0
        if self.reader:
            self.reader.close()


class Daemon:
    def __init__(self, bus: Gio.DBusConnection, runner=None):
        self.bus = bus
        self.runner = runner or Runner(bus, Keyboard(bus))
        self.active_app = ActiveApp(bus)
        self.pads: dict[str, Pad] = {}
        self.locked = False
        self.in_front = True  # false while another user is switched in
        self.config_error = ""
        self.config = config.default()
        self._path = config.config_path()
        self._load()
        self._reload = 0
        self._watch = config.Watch(self._config_changed)
        self._register()
        self._watch_session()
        self._asked = {}  # sysname: when KWin was last asked about it
        self.touchpads = kwin.Touchpads(bus, self._kwin_changed)
        self.libinput = libinput.Libinput()
        self._source = GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, self.libinput.fd, GLib.IOCondition.IN, self._input)
        self._input()

    # Configuration

    def _load(self):
        try:
            self.config = config.load(self._path)
            self.config_error = ""
        except (config.ConfigError, OSError) as e:
            self.config_error = str(e)
            log.error("Keeping the previous settings, %s: %s", self._path, e)
        self.active_app.want(self.config["enabled"] and len(self.config["profiles"]) > 1)

    def _config_changed(self):
        if self._reload:
            return

        def reload():
            self._reload = 0
            self._load()
            return GLib.SOURCE_REMOVE

        self._reload = GLib.timeout_add(50, reload)

    # Session state

    def _watch_session(self):
        def locked(*args):
            self.locked = args[-1].unpack()[0]

        self.bus.signal_subscribe("org.freedesktop.ScreenSaver", "org.freedesktop.ScreenSaver", "ActiveChanged",
                                  "/org/freedesktop/ScreenSaver", None, Gio.DBusSignalFlags.NONE, locked)
        try:
            self.locked = self.bus.call_sync(
                "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver",
                "GetActive", None, None, Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        except GLib.Error as e:
            log.warning("Cannot tell whether the screen is locked: %s", e.message)
        try:
            system = Gio.bus_get_sync(Gio.BusType.SYSTEM)

            def get(path, interface, name):
                return system.call_sync(
                    "org.freedesktop.login1", path, "org.freedesktop.DBus.Properties", "Get",
                    GLib.Variant("(ss)", (interface, name)), None, Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]

            session = get("/org/freedesktop/login1/user/self", "org.freedesktop.login1.User", "Display")[1]

            def changed(*args):
                self.in_front = args[-1].unpack()[1].get("Active", self.in_front)

            system.signal_subscribe("org.freedesktop.login1", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                    session, None, Gio.DBusSignalFlags.NONE, changed)
            self.in_front = get(session, "org.freedesktop.login1.Session", "Active")
            self._system = system
        except (GLib.Error, TypeError) as e:
            log.warning("Cannot follow user switching: %s", e)

    def _kwin_changed(self):
        self.mouse = evdev.mouse_connected()

    def is_off(self, sysname):
        """Switched off in KDE. We read the touchpad ourselves, so KWin does not stop its events for us."""
        now = time.monotonic()
        if sysname in self.touchpads.devices and now - self._asked.get(sysname, -1) >= 1:
            self._asked[sysname] = now
            try:
                self.touchpads.reread(sysname)
            except GLib.Error:
                pass  # KWin is restarting: go by what it said last
        pad = self.touchpads.devices.get(sysname, {})
        return not pad.get("enabled", True) or bool(pad.get("disableEventsOnExternalMouse") and self.mouse)

    # Gestures

    def lookup(self, slot):
        if not self.config["enabled"] or not self.in_front:
            return None
        binding = config.find_binding(self.config, slot, self.active_app.app)
        if binding and self.locked and not ACTIONS[binding["type"]].when_locked:
            return None
        return binding

    def fire(self, slot):
        binding = self.lookup(slot)
        if not binding:
            return
        log.debug("%s: %s", slot, describe(binding))
        try:
            self.runner.run(binding)
            self._emit("Triggered", GLib.Variant("(ss)", (slot, describe(binding))))
        except Exception:  # GLib stops calling an input handler that raises, which would end all gestures
            log.exception("%s failed", slot)

    @staticmethod
    def schedule(ms, callback):
        def run():
            nonlocal source
            source = 0
            callback()
            return GLib.SOURCE_REMOVE

        source = GLib.timeout_add(int(ms), run)

        def cancel():
            if source:
                GLib.source_remove(source)

        return cancel

    def _input(self, *_):
        for e in self.libinput.events():
            if e.type == libinput.DEVICE_ADDED:
                log.info("Touchpad: %s", e.name)
                self.pads[e.sysname] = Pad(self, e.name, e.sysname)
                self._touchpads_changed()
                continue
            pad = self.pads.get(e.sysname)
            if not pad:
                continue
            if e.type == libinput.DEVICE_REMOVED:
                self.pads.pop(e.sysname).close()
                self._touchpads_changed()
            elif e.type in (libinput.SWIPE_BEGIN, libinput.PINCH_BEGIN):
                pad.gestures.begin(e.fingers)
            elif e.type == libinput.SWIPE_UPDATE:
                pad.gestures.swipe(e.dx, e.dy)
            elif e.type == libinput.PINCH_UPDATE:
                pad.gestures.pinch(e.scale, e.angle)
            elif e.type == libinput.HOLD_BEGIN:
                pad.gestures.hold_begin(e.fingers)
            else:
                pad.gestures.end()
        return GLib.SOURCE_CONTINUE

    # D-Bus

    def _register(self):
        info = Gio.DBusNodeInfo.new_for_xml(INTERFACE).interfaces[0]
        self.bus.register_object(DAEMON_PATH, info, self._method, self._property, None)

    def _emit(self, name, args):
        self.bus.emit_signal(None, DAEMON_PATH, DAEMON_NAME, name, args)

    def _touchpads_changed(self):
        self.bus.emit_signal(None, DAEMON_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged", GLib.Variant(
            "(sa{sv}as)", (DAEMON_NAME, {"Touchpads": GLib.Variant("as", [p.name for p in self.pads.values()])}, [])))

    def _property(self, _bus, _sender, _path, _interface, name):
        if name == "Version":
            return GLib.Variant("s", __version__)
        if name == "Touchpads":
            return GLib.Variant("as", [p.name for p in self.pads.values()])
        return GLib.Variant("s", self.config_error)

    def _method(self, _bus, _sender, _path, _interface, method, args, invocation):
        if method == "SetActiveApp":
            self.active_app.app = args.unpack()[0]
        elif method == "Run":  # the "Try it" button
            try:
                binding = config.check_binding("tap:4", json.loads(args.unpack()[0]))
            except ValueError as e:
                invocation.return_dbus_error(DAEMON_NAME + ".Error", str(e))
                return
            self.runner.run(binding)
        invocation.return_value(None)

    def close(self):
        GLib.source_remove(self._source)  # before libinput goes, or the loop would call into freed memory
        self.active_app.want(False)
        for pad in self.pads.values():
            pad.close()
        self.libinput.close()


def main() -> int:
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                          GLib.Variant("(su)", (DAEMON_NAME, 4)), None, Gio.DBusCallFlags.NONE, -1, None)
    if reply.unpack()[0] != 1:
        log.error("Glissando is already running")
        return 3  # glissando.service does not retry on this
    loop = GLib.MainLoop()
    daemon = Daemon(bus)
    if not daemon.pads:
        log.warning("No touchpad can be opened yet. Run 'glissando doctor' to see why.")
    for number in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, number, lambda: loop.quit() or GLib.SOURCE_REMOVE)
    log.info("Ready")
    loop.run()
    daemon.close()
    return 0
