"""Everything the QML interface needs, as one object called `backend`."""

import copy
import json
import os
from pathlib import Path

from gi.repository import Gio, GLib
from PySide6.QtCore import Property, QKeyCombination, QObject, QSocketNotifier, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QKeySequence

from .. import DAEMON_NAME, DAEMON_PATH, __version__, config, evdev, fusuma, kwin, service
from ..actions import ACTIONS, describe
from ..slots import SLOTS, conflict


class Backend(QObject):
    configChanged = Signal()
    touchpadsChanged = Signal()
    healthChanged = Signal()
    contactsChanged = Signal()
    liveChanged = Signal()
    desktopsChanged = Signal()
    triggered = Signal(str, str, arguments=["slot", "action"])
    message = Signal(str, bool, arguments=["text", "undoable"])

    def __init__(self, bus: Gio.DBusConnection, parent=None):
        super().__init__(parent)
        self.bus = bus
        self._undo = None
        self._unconfirmed = ""  # a touchpad that was switched off, until the user confirms it
        self._contacts, self._reader, self._notifier = [], None, None
        self._load_error = ""
        self._config = config.default()
        self._read_config()
        self._layout = (1, 1)
        self._read_desktops()
        self._health = []
        self._fusuma = False
        self.kwin = kwin.Touchpads(bus, self.touchpadsChanged.emit)

        self._watch = config.Watch(self._reload)
        bus.signal_subscribe(DAEMON_NAME, DAEMON_NAME, "Triggered", DAEMON_PATH, None, Gio.DBusSignalFlags.NONE,
                             lambda *a: self.triggered.emit(*a[-1].unpack()))
        bus.signal_subscribe("org.kde.KWin", "org.kde.KWin.VirtualDesktopManager", None, "/VirtualDesktopManager", None,
                             Gio.DBusSignalFlags.NONE, lambda *_: self._read_desktops())
        Gio.bus_watch_name_on_connection(bus, DAEMON_NAME, Gio.BusNameWatcherFlags.NONE,
                                         lambda *_: self.refreshHealth(), lambda *_: self.refreshHealth())

    # Configuration

    def _read_config(self):
        try:
            self._config, self._load_error = config.load(), ""
        except (config.ConfigError, OSError) as e:
            self._load_error = str(e)

    def _reload(self):
        before = (self._config, self._load_error)
        self._read_config()
        if before != (self._config, self._load_error):
            self.configChanged.emit()

    def _change(self, edit, text="", undoable=False):
        """Apply `edit` to a copy and save it. A damaged file is never overwritten silently."""
        if self._load_error:
            self.message.emit("The settings file is damaged. Reset it first.", False)
            return False
        data = copy.deepcopy(self._config)
        try:
            edit(data)
            config.save(data)
        except (ValueError, OSError) as e:
            self.message.emit(f"Not saved: {e}", False)
            return False
        self._undo = self._config if undoable else None
        self._config = config.check(data)
        self.configChanged.emit()
        if text:
            self.message.emit(text, undoable)
        return True

    loadError = Property(str, lambda self: self._load_error, notify=configChanged)
    enabled = Property(bool, lambda self: self._config["enabled"], notify=configChanged)
    sensitivity = Property(float, lambda self: self._config["sensitivity"], notify=configChanged)
    holdMs = Property(int, lambda self: self._config["hold_ms"], notify=configChanged)
    edgeMm = Property(float, lambda self: self._config["edge_mm"], notify=configChanged)
    version = Property(str, lambda self: __version__, constant=True)

    @Property("QVariantList", notify=configChanged)
    def profiles(self):
        return [{"name": p["name"], "app": p["apps"][0] if p["apps"] else "", "icon": _icon(p["apps"]),
                 "count": len(p["bindings"])} for p in self._config["profiles"]]

    @Property("QVariantList", constant=True)
    def presets(self):
        return [{"name": name, "about": p["about"],
                 "lines": [f"{_where(slot)}: {describe(b)}" for slot, b in p["bindings"].items()]}
                for name, p in config.PRESETS.items()]

    @Slot()
    def undo(self):
        if self._undo:
            previous, self._undo = self._undo, None
            self._change(lambda data: (data.clear(), data.update(previous)))

    @Slot(str, "QVariant")
    def setSetting(self, name, value):
        self._change(lambda data: data.update({name: int(value) if name == "hold_ms" else value}))

    @Slot(int, str, str, result=bool)
    def setBinding(self, profile, slot, binding):
        return self._change(lambda data: data["profiles"][profile]["bindings"].update({slot: json.loads(binding)}))

    @Slot(int, str)
    def removeBinding(self, profile, slot):
        self._change(lambda data: data["profiles"][profile]["bindings"].pop(slot, None),
                     f"{_where(slot)} removed", True)

    @Slot(str, str, result=int)
    def addProfile(self, app, name):
        """Returns the profile's position, also when the app already had one."""
        for i, p in enumerate(self._config["profiles"]):
            if app in p["apps"]:
                return i
        apps = [app]
        info = _desktop(app + ".desktop")
        if info and (wm_class := info.get_startup_wm_class()) and wm_class.lower() != app.lower():
            apps.append(wm_class)  # what older X11 apps call themselves
        self._change(lambda data: data["profiles"].append({"name": name, "apps": apps, "bindings": {}}))
        return len(self._config["profiles"]) - 1

    @Slot(int)
    def removeProfile(self, index):
        name = self._config["profiles"][index]["name"]
        self._change(lambda data: data["profiles"].pop(index), f"{name} removed", True)

    @Slot(int, str)
    def applyPreset(self, profile, name):
        preset = copy.deepcopy(config.PRESETS[name]["bindings"])
        self._change(lambda data: data["profiles"][profile].update(bindings=preset),
                     f"{name} set up for {self._config['profiles'][profile]['name']}", True)

    @Slot(QUrl)
    def exportTo(self, url):
        try:
            config.save(self._config, Path(url.toLocalFile()))
            self.message.emit("Settings exported", False)
        except OSError as e:
            self.message.emit(f"Could not export: {e.strerror}", False)

    @Slot(QUrl, result=str)
    def inspect(self, url):
        """Shell commands hidden in someone else's settings, so the user sees them before importing."""
        try:
            data = config.read(Path(url.toLocalFile()))
        except (ValueError, OSError) as e:
            self.message.emit(f"Could not import: {e}", False)
            return "error"
        return "\n".join(b["command"] for p in data["profiles"] for b in p["bindings"].values() if b["type"] == "command")

    @Slot(QUrl)
    def importFrom(self, url):
        try:
            data = config.read(Path(url.toLocalFile()))
        except (ValueError, OSError) as e:
            self.message.emit(f"Could not import: {e}", False)
            return
        self._change(lambda current: current.update(data), "Settings imported", True)

    @Slot()
    def resetConfig(self):
        """Start over. A file that could not be read is kept next to the new one."""
        path = config.config_path()
        if self._load_error:
            try:
                os.replace(path, path.with_suffix(".json.broken"))
            except OSError as e:
                self.message.emit(f"Could not set the damaged file aside: {e.strerror}", False)
                return
            self._load_error = ""
        self._change(lambda data: (data.clear(), data.update(config.default())), "Back to the starting setup", True)

    # Gestures and actions

    def _read_desktops(self):
        def get(name):
            return self.bus.call_sync(
                "org.kde.KWin", "/VirtualDesktopManager", "org.freedesktop.DBus.Properties", "Get",
                GLib.Variant("(ss)", ("org.kde.KWin.VirtualDesktopManager", name)), None,
                Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]

        try:
            self._layout = (get("count"), get("rows"))
        except GLib.Error:
            return
        self.desktopsChanged.emit()

    @Slot(int, str, result="QVariantList")
    def slots(self, profile, tab):
        if not 0 <= profile < len(self._config["profiles"]):
            return []
        own = self._config["profiles"][profile]["bindings"]
        everywhere = self._config["profiles"][0]["bindings"]
        rows = []
        for slot in SLOTS.values():
            if slot.tab != tab:
                continue
            binding = own.get(slot.id)
            inherited = binding is None and profile > 0 and slot.id in everywhere
            shown = everywhere[slot.id] if inherited else binding
            rows.append({
                "id": slot.id, "label": slot.label, "moving": slot.moving, "action": describe(shown),
                "icon": ACTIONS[shown["type"]].icon if shown else "", "set": binding is not None,
                "inherited": inherited, "binding": json.dumps(shown) if shown else "",
                "conflict": conflict(slot.id, *self._layout),
                "warning": conflict(slot.id, *self._layout) if shown and shown["type"] != "none" else "",
            })
        return rows

    @Slot(int, str, result=int)
    def countIn(self, profile, tab):
        if not 0 <= profile < len(self._config["profiles"]):
            return 0
        return sum(SLOTS[s].tab == tab for s in self._config["profiles"][profile]["bindings"])

    @Slot(str, result=str)
    def where(self, slot):
        return _where(slot)

    @Property("QVariantList", constant=True)
    def actions(self):
        return [{"type": kind, "label": a.label, "group": a.group, "icon": a.icon, "fields": list(a.fields),
                 "repeats": a.repeats} for kind, a in ACTIONS.items() if kind != "none"]

    @Slot(str)
    def tryBinding(self, binding):
        def done(bus, result):
            try:
                bus.call_finish(result)
            except GLib.Error as e:
                self.message.emit("Turn gestures on first." if not self.daemonRunning else f"That did not work: {e.message}", False)

        self.bus.call(DAEMON_NAME, DAEMON_PATH, DAEMON_NAME, "Run", GLib.Variant("(s)", (binding,)), None,
                      Gio.DBusCallFlags.NO_AUTO_START, 3000, None, done)

    @Slot(str, result=str)
    def checkKeys(self, text):
        from ..keys import parse

        try:
            parse(text)
            return ""
        except ValueError as e:
            return str(e)

    @Slot(int, int, result=str)
    def keyText(self, key, modifiers):
        """The name of a pressed combination, or "" while only modifiers are down."""
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr, Qt.Key.Key_unknown, 0):
            return ""
        if key == Qt.Key.Key_Backtab:
            key = Qt.Key.Key_Tab
        keep = Qt.KeyboardModifier(modifiers) & ~Qt.KeyboardModifier.KeypadModifier & ~Qt.KeyboardModifier.GroupSwitchModifier
        text = QKeySequence(QKeyCombination(keep, Qt.Key(key))).toString(QKeySequence.SequenceFormat.PortableText)
        return text if not self.checkKeys(text) else ""

    @Slot(result="QVariantList")
    def apps(self):
        found = {}
        for info in Gio.AppInfo.get_all():
            if info.should_show() and info.get_id():
                icon = info.get_icon()
                found[info.get_id()] = {"id": info.get_id().removesuffix(".desktop"), "name": info.get_display_name(),
                                        "icon": icon.to_string() if icon else "application-x-executable"}
        return sorted(found.values(), key=lambda a: a["name"].casefold())

    @Slot(result="QVariantList")
    def kdeShortcuts(self):
        """Every global action KDE and the installed apps offer, whether or not it has a key."""
        out = []
        try:
            def call(path, interface, method):
                return self.bus.call_sync("org.kde.kglobalaccel", path, interface, method, None, None,
                                          Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]

            for path in call("/kglobalaccel", "org.kde.KGlobalAccel", "allComponents"):
                for info in call(path, "org.kde.kglobalaccel.Component", "allShortcutInfos"):
                    action, label, component, group = info[:4]
                    out.append({"action": action, "label": label.replace("&", "") or action, "component": component, "group": group})
        except GLib.Error as e:
            self.message.emit(f"KDE's shortcuts cannot be listed: {e.message}", False)
        return sorted(out, key=lambda s: (s["group"].casefold(), s["label"].casefold()))

    # Touchpad settings

    @Property("QVariantList", notify=touchpadsChanged)
    def touchpads(self):
        return [{"id": sysname, "name": v["name"], "width": v["size"][0], "height": v["size"][1],
                 **{s: v.get(s) for s in kwin.SETTINGS},
                 "can": {s: self.kwin.can(sysname, s) for s in kwin.SETTINGS}}
                for sysname, v in self.kwin.devices.items()]

    @Slot(str, str, "QVariant")
    def setTouchpad(self, sysname, setting, value):
        try:
            self.kwin.set(sysname, setting, value)
        except (GLib.Error, KeyError) as e:
            self.message.emit(f"KDE refused the change: {e}", False)
            self.kwin.refresh()

    @Slot(str)
    def switchOff(self, sysname):
        self._unconfirmed = sysname
        self.setTouchpad(sysname, "enabled", False)

    @Slot(bool)
    def settleOff(self, keep):
        """Keep the touchpad off, or switch it back on when nobody confirmed. Safe to call more than once."""
        sysname, self._unconfirmed = self._unconfirmed, ""
        if sysname and not keep:
            self.setTouchpad(sysname, "enabled", True)

    @Slot(str)
    def resetTouchpad(self, sysname):
        try:
            self.kwin.reset(sysname)
            self.message.emit("Touchpad settings are back to their defaults", False)
        except (GLib.Error, KeyError) as e:
            self.message.emit(f"KDE refused the change: {e}", False)

    # Service and health

    @Slot()
    def refreshHealth(self):
        self.kwin.refresh()  # something else may have changed the touchpad settings
        self._fusuma = fusuma.running()
        self._health = [{"ok": ok, "text": text, "fix": fix} for ok, text, fix in service.checks()]
        self.healthChanged.emit()

    health = Property("QVariantList", lambda self: self._health, notify=healthChanged)
    fusumaRunning = Property(bool, lambda self: self._fusuma, notify=healthChanged)

    @Property(bool, notify=healthChanged)
    def daemonRunning(self):
        # Asks the bus, not systemd, so a service started by hand counts too.
        return self.bus.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "NameHasOwner",
                                  GLib.Variant("(s)", (DAEMON_NAME,)), None, Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]

    @Slot()
    def startService(self):
        if error := service.enable():
            self.message.emit(f"The service did not start: {error}", False)

    @Slot(result=str)
    def fusumaLosses(self):
        """What would stop working after taking over, "" when everything can be imported."""
        try:
            bindings, skipped = fusuma.read()
        except (ValueError, OSError) as e:
            self.message.emit(f"Nothing imported: {e}", False)
            return "error"
        return ", ".join(skipped) or ("" if bindings else "all of them, nothing in its settings could be used")

    @Slot()
    def importFusuma(self):
        try:
            bindings, skipped = fusuma.read()
        except (ValueError, OSError) as e:
            self.message.emit(f"Nothing imported: {e}", False)
            return
        if error := service.enable():
            self.message.emit(f"Fusuma stays on, because the service did not start: {error}", False)
            return
        text = f"{len(bindings)} gestures imported, Fusuma is off"
        if skipped:
            text += f". Not imported: {', '.join(skipped)}"
        if self._change(lambda data: data["profiles"][0]["bindings"].update(bindings), text):
            fusuma.turn_off()
            self.refreshHealth()

    # Live view

    contacts = Property("QVariantList", lambda self: self._contacts, notify=contactsChanged)
    liveWidth = Property(float, lambda self: self._reader.width if self._reader else 0, notify=liveChanged)
    liveHeight = Property(float, lambda self: self._reader.height if self._reader else 0, notify=liveChanged)

    @Slot(bool)
    def setLive(self, on):
        if self._reader:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._reader.close()
            self._reader, self._notifier, self._contacts = None, None, []
            self.contactsChanged.emit()
        if on:
            for path in evdev.find_touchpads():
                try:
                    self._reader = evdev.ContactReader(path)
                except OSError:
                    continue
                self._notifier = QSocketNotifier(self._reader.fd, QSocketNotifier.Type.Read, self)
                self._notifier.activated.connect(self._live)
                break
        self.liveChanged.emit()

    def _live(self, *_):
        try:
            frames = [item[2] for item in self._reader.read() if item[0] == "frame"]
        except OSError:
            self.setLive(False)
            return
        if frames:
            self._contacts = [{"key": k, "x": x, "y": y} for k, (x, y) in frames[-1].items()]
            self.contactsChanged.emit()


def _desktop(desktop_id):
    return next((a for a in Gio.AppInfo.get_all() if a.get_id() == desktop_id), None)


def _icon(apps):
    if not apps:
        return "globe-symbolic"
    info = _desktop(apps[0] + ".desktop")
    icon = info and info.get_icon()
    return icon.to_string() if icon else "application-x-executable"


def _where(slot_id):
    slot = SLOTS[slot_id]
    return f"{slot.label}, {slot.tab} fingers" if slot.tab.isdigit() else slot.label
