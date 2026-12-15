"""Touchpad settings, read from and written to KWin. It applies and stores every change itself."""

import logging

from gi.repository import Gio, GLib

log = logging.getLogger(__name__)
NAME, ROOT, DEVICE = "org.kde.KWin", "/org/kde/KWin/InputDevice", "org.kde.KWin.InputDevice"
PROPERTIES = "org.freedesktop.DBus.Properties"

# setting: (property saying the device can do it, property holding the default or a plain value)
SETTINGS = {
    "enabled": ("supportsDisableEvents", "enabledByDefault"),
    "disableEventsOnExternalMouse": ("supportsDisableEventsOnExternalMouse", "disableEventsOnExternalMouseEnabledByDefault"),
    "disableWhileTyping": ("supportsDisableWhileTyping", "disableWhileTypingEnabledByDefault"),
    "leftHanded": ("supportsLeftHanded", "leftHandedEnabledByDefault"),
    "pointerAcceleration": ("supportsPointerAcceleration", "defaultPointerAcceleration"),
    "pointerAccelerationProfileAdaptive": ("supportsPointerAccelerationProfileAdaptive", "defaultPointerAccelerationProfileAdaptive"),
    "pointerAccelerationProfileFlat": ("supportsPointerAccelerationProfileFlat", "defaultPointerAccelerationProfileFlat"),
    "tapToClick": (None, "tapToClickEnabledByDefault"),
    "tapAndDrag": (None, "tapAndDragEnabledByDefault"),
    "tapDragLock": (None, "tapDragLockEnabledByDefault"),
    "lmrTapButtonMap": ("supportsLmrTapButtonMap", "lmrTapButtonMapEnabledByDefault"),
    "middleEmulation": ("supportsMiddleEmulation", "middleEmulationEnabledByDefault"),
    "scrollTwoFinger": ("supportsScrollTwoFinger", "scrollTwoFingerEnabledByDefault"),
    "scrollEdge": ("supportsScrollEdge", "scrollEdgeEnabledByDefault"),
    "naturalScroll": ("supportsNaturalScroll", "naturalScrollEnabledByDefault"),
    "scrollFactor": (None, 1.0),
    "clickMethodAreas": ("supportsClickMethodAreas", "defaultClickMethodAreas"),
    "clickMethodClickfinger": ("supportsClickMethodClickfinger", "defaultClickMethodClickfinger"),
}
# Choosing one of these switches the others off, so a reset only ever turns the default one on.
_CHOICES = {"pointerAccelerationProfileAdaptive", "pointerAccelerationProfileFlat", "scrollTwoFinger", "scrollEdge",
            "clickMethodAreas", "clickMethodClickfinger"}


def touchpads_from(values: dict) -> bool:
    return bool(values.get("touchpad")) and not values.get("isVirtual")


class Touchpads:
    """`changed()` is called whenever a touchpad appears, goes away, or gets new settings from anywhere."""

    def __init__(self, bus: Gio.DBusConnection, changed=lambda: None):
        self.bus, self.changed = bus, changed
        self.devices: dict[str, dict] = {}  # sysname: KWin's properties
        bus.signal_subscribe(NAME, PROPERTIES, "PropertiesChanged", None, DEVICE,
                             Gio.DBusSignalFlags.NONE, self._device_changed)
        for name in ("deviceAdded", "deviceRemoved"):
            bus.signal_subscribe(NAME, None, name, ROOT, None, Gio.DBusSignalFlags.NONE, lambda *_: self.refresh())
        self.refresh()

    def _call(self, path, interface, method, args):
        return self.bus.call_sync(NAME, path, interface, method, args, None, Gio.DBusCallFlags.NONE, 2000, None).unpack()

    def refresh(self):
        found = {}
        try:
            xml = self._call(ROOT, "org.freedesktop.DBus.Introspectable", "Introspect", None)[0]
            for node in Gio.DBusNodeInfo.new_for_xml(xml).nodes:
                try:
                    values = self._call(f"{ROOT}/{node.path}", PROPERTIES, "GetAll", GLib.Variant("(s)", (DEVICE,)))[0]
                except GLib.Error:
                    continue  # unplugged in between
                if touchpads_from(values):
                    found[node.path] = values
        except GLib.Error as e:
            log.warning("KWin's touchpad settings are not available: %s", e.message)
        self.devices = found
        self.changed()

    def _device_changed(self, _bus, _sender, path, _interface, _signal, args):
        device = self.devices.get(path.rsplit("/", 1)[1])
        if device is not None:
            device.update(args.unpack()[1])
            self.changed()

    def can(self, sysname, setting):
        values = self.devices[sysname]
        support = SETTINGS[setting][0]
        if setting.startswith("tap"):
            return values.get("tapFingerCount", 0) > 0
        return setting in values and (support is None or bool(values.get(support)))

    def set(self, sysname, setting, value):
        kind = "d" if setting in ("pointerAcceleration", "scrollFactor") else "b"
        self._call(f"{ROOT}/{sysname}", PROPERTIES, "Set",
                   GLib.Variant("(ssv)", (DEVICE, setting, GLib.Variant(kind, value))))
        # Choosing an option flips its alternatives, so read everything back.
        self.devices[sysname] = self._call(f"{ROOT}/{sysname}", PROPERTIES, "GetAll", GLib.Variant("(s)", (DEVICE,)))[0]
        self.changed()

    def default(self, sysname, setting):
        standard = SETTINGS[setting][1]
        return self.devices[sysname].get(standard) if isinstance(standard, str) else standard

    def reset(self, sysname):
        for setting in SETTINGS:
            if not self.can(sysname, setting):
                continue
            value = self.default(sysname, setting)
            if value is None or (setting in _CHOICES and not value) or self.devices[sysname][setting] == value:
                continue
            self.set(sysname, setting, value)
