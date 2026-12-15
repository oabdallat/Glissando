"""Clicks through the real interface, off screen, with a made-up touchpad. Set GLISSANDO_SHOTS=folder to keep pictures."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from gi.repository import Gio, GLib  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt, QUrl, qInstallMessageHandler  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from glissando import config, kwin, service  # noqa: E402
from glissando.ui import app as ui  # noqa: E402

PAD = {
    "touchpad": True, "name": "Test Touchpad", "size": (120.0, 75.0), "tapFingerCount": 3,
    **{spec[0]: True for spec in kwin.SETTINGS.values() if spec[0]},
    **{spec[1]: False for spec in kwin.SETTINGS.values() if isinstance(spec[1], str)},
    **{name: False for name in kwin.SETTINGS}, "enabled": True, "enabledByDefault": True, "tapToClick": True,
    "pointerAcceleration": 0.0, "defaultPointerAcceleration": 0.0, "scrollFactor": 1.0, "scrollTwoFinger": True,
    "scrollTwoFingerEnabledByDefault": True, "pointerAccelerationProfileAdaptive": True, "clickMethodAreas": True,
}


class FakeKWin(kwin.Touchpads):
    """KWin with one touchpad that remembers what was written to it."""

    def refresh(self):
        if not self.devices:
            self.devices = {"event5": dict(PAD)}
        self.changed()

    def set(self, sysname, setting, value):
        self.devices[sysname][setting] = value
        self.changed()


class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ui.application()
        cls.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.enterContext(mock.patch.dict(os.environ, XDG_CONFIG_HOME=home.name))
        self.enterContext(mock.patch.object(kwin, "Touchpads", FakeKWin))
        self.enable = self.enterContext(mock.patch.object(service, "enable", return_value=""))
        self.complaints = []
        qInstallMessageHandler(lambda _type, _context, text: self.complaints.append(text))
        self.addCleanup(qInstallMessageHandler, None)

    def open(self):
        self.engine, self.backend = ui.create(self.bus)
        self.window = self.engine.rootObjects()[0]
        self.messages = []
        self.backend.message.connect(lambda text, _undo: self.messages.append(text))
        self.addCleanup(self.close)
        self.wait()

    def close(self):
        self.window.close()
        self.engine.deleteLater()
        self.wait()
        # Kirigami says this about every page it creates from a URL.
        ours = [c for c in self.complaints if "/glissando/ui/qml/" in c and "not placed in the graphics scene" not in c]
        self.assertEqual(ours, [])

    def wait(self, ms=350):
        QTest.qWait(ms)

    def shot(self, name):
        if folder := os.environ.get("GLISSANDO_SHOTS"):
            self.wait(400)
            self.window.grabWindow().save(f"{folder}/{name}.png")

    def items(self, root=None):
        """Every visible item, front-most windows and dialogs last."""
        stack = [root or self.window.contentItem()]
        while stack:
            item = stack.pop()
            if isinstance(item, QQuickItem) and item.isVisible():
                yield item
                stack.extend(reversed(item.childItems()))

    def find(self, text, kind=""):
        found = [i for i in self.items() if i.property("text") == text and kind in i.metaObject().className()
                 and i.width() > 0 and i.height() > 0]
        self.assertTrue(found, f"{text!r} is not on screen")
        return found[-1]

    def shows(self, text):
        return any(i.property("text") == text for i in self.items())

    def click(self, target, kind=""):
        item = self.find(target, kind) if isinstance(target, str) else target
        center = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(center))
        self.wait()

    def type(self, text):
        for c in text:
            QTest.keyClick(self.window, c)
        self.wait(100)

    def binding(self, slot, profile=0):
        return config.load()["profiles"][profile]["bindings"].get(slot)

    def test_every_page_opens(self):
        self.open()
        for i, name in enumerate(("Gestures", "Touchpad", "Live view", "Settings"), 1):
            QTest.keyClick(self.window, getattr(Qt.Key, f"Key_{i}"), Qt.KeyboardModifier.ControlModifier)
            self.wait()
            self.assertEqual(self.window.property("current"), name)
            self.shot(f"page-{i}")
        for tab in ("2 fingers", "4 fingers", "5 fingers", "Edges"):
            self.window.metaObject()
            if self.window.property("current") != "Gestures":
                self.click("Gestures")
            self.click(tab)
            self.shot("tab-" + tab.split()[0])

    def test_set_an_action_by_hand(self):
        self.open()
        self.click("Swipe left")
        self.type("mute")
        self.click("Mute")
        self.shot("editor")
        self.click("Save")
        self.assertEqual(self.binding("swipe:3:left"), {"type": "mute"})
        self.assertFalse(self.shows("Save"))

    def test_a_moving_action_repeats_by_itself(self):
        self.open()
        self.click("Swipe right")
        self.type("volume up")
        self.click("Volume up")
        self.shot("editor-volume")
        self.click("Save")
        self.assertEqual(self.binding("swipe:3:right"), {"type": "volume-up", "step": 2, "repeat": True, "every": 3})

    def test_choosing_with_the_keyboard(self):
        self.open()
        self.click("Swipe right")
        self.type("brightness up")
        QTest.keyClick(self.window, Qt.Key.Key_Return)
        self.wait()
        self.click("Save")
        self.assertEqual(self.binding("swipe:3:right"), {"type": "brightness-up", "step": 2, "repeat": True, "every": 3})

    def test_enter_without_a_search_changes_nothing(self):
        self.open()
        self.click("Swipe down")
        QTest.keyClick(self.window, Qt.Key.Key_Return)
        self.wait()
        self.click("Save")
        self.assertEqual(self.binding("swipe:3:down")["type"], "volume-down")

    def test_live_view_survives_a_second_click(self):
        calls = []
        with mock.patch.object(ui.Backend, "setLive", lambda _self, on: calls.append(on)):
            self.open()
            self.click("Live view")
            self.click("Live view", "ItemDelegate")
            self.assertEqual(calls, [True])

    def test_taking_over_fusuma_asks_before_losing_gestures(self):
        from glissando import fusuma

        with mock.patch.object(fusuma, "running", return_value=True), mock.patch.object(fusuma, "turn_off") as off, \
                mock.patch.object(fusuma, "read", return_value=({"swipe:3:left": {"type": "lock"}}, ["swipe:3:right"])) as read:
            self.open()
            self.click("Take over")
            off.assert_not_called()
            self.shot("take-over")
            self.click("Cancel")
            off.assert_not_called()
            self.click("Take over")
            self.click("Switch Fusuma off anyway")
            off.assert_called_once()
            self.assertEqual(self.binding("swipe:3:left"), {"type": "lock"})
            read.return_value = ({"swipe:3:left": {"type": "mute"}}, [])
            self.click("Take over")
            self.assertEqual(off.call_count, 2)
            self.enable.return_value = "no such service"
            read.return_value = ({"swipe:3:left": {"type": "lock"}}, [])
            self.click("Take over")
            self.assertEqual(off.call_count, 2)  # Fusuma stays on when Glissando cannot replace it
            self.assertEqual(self.binding("swipe:3:left"), {"type": "mute"})
            self.assertIn("no such service", self.messages[-1])

    def test_record_keys(self):
        self.open()
        self.click("Press and hold")
        self.type("press keys")
        self.click("Press keys")
        self.assertFalse(self.find("Save", "Button").isEnabled())
        self.click("Record")
        QTest.keyClick(self.window, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.wait()
        self.shot("editor-keys")
        self.click("Save")
        self.assertEqual(self.binding("hold:3"), {"type": "keys", "keys": "Ctrl+Shift+Tab"})

    def test_cancel_changes_nothing(self):
        self.open()
        self.click("Swipe up")
        self.type("lock")
        self.click("Lock screen")
        self.click("Cancel")
        self.assertFalse(config.config_path().exists())

    def test_app_profile(self):
        apps = [{"id": "org.example.Browser", "name": "Example Browser", "icon": "x"}]
        self.open()
        with mock.patch.object(type(self.backend), "apps", lambda _self: apps):
            index = self.backend.addProfile("org.example.Browser", "Example Browser")
        self.wait()
        self.assertEqual(index, 1)
        self.assertEqual(self.backend.addProfile("org.example.Browser", "Again"), 1)
        self.click("Example Browser")
        self.assertTrue(self.shows("Volume up 2% (everywhere)"))
        self.shot("profile")
        self.click("Swipe up")
        self.click("Do nothing")
        self.click("Save")
        self.assertEqual(self.binding("swipe:3:up", 1), {"type": "none"})
        self.click("Remove app")
        self.assertEqual(len(config.load()["profiles"]), 1)
        self.backend.undo()
        self.assertEqual(len(config.load()["profiles"]), 2)

    def test_pick_an_app_and_a_kde_shortcut(self):
        apps = [{"id": "org.example.A", "name": "Alpha", "icon": ""}, {"id": "org.example.B", "name": "Beta", "icon": ""}]
        keys = [{"action": "Do It", "label": "Do it now", "component": "kwin", "group": "KWin"}]
        with mock.patch.object(ui.Backend, "apps", lambda _self: apps), mock.patch.object(ui.Backend, "kdeShortcuts", lambda _self: keys):
            self.open()
            self.click("Swipe left")
            self.type("open an app")
            self.click("Open an app")
            self.click("Choose an app", "Button")
            self.shot("picker")
            self.type("bet")
            self.click("Beta")
            self.click("Save")
            self.assertEqual(self.binding("swipe:3:left"), {"type": "app", "app": "org.example.B", "label": "Beta"})
            self.click("Swipe right")
            self.type("any kde")
            self.click("Any KDE shortcut")
            self.click("Choose a shortcut", "Button")
            self.click("Do it now")
            self.click("Save")
        self.assertEqual(self.binding("swipe:3:right"), {"type": "kde", "component": "kwin", "action": "Do It", "label": "Do it now"})

    def test_presets_and_undo(self):
        self.open()
        self.click("Presets")
        self.shot("presets")
        self.click("Use")  # the last one, Browsing
        self.assertEqual(self.binding("swipe:3:left")["type"], "keys")
        self.backend.undo()
        self.assertIsNone(self.binding("swipe:3:left"))

    def test_touchpad_settings_reach_kwin(self):
        self.open()
        self.click("Touchpad")
        self.click("Left-handed")
        device = self.backend.kwin.devices["event5"]
        self.assertTrue(device["leftHanded"])
        device["leftHanded"] = False  # changed in System Settings
        self.backend.refreshHealth()  # as when the window comes to the front
        self.wait()
        self.assertFalse(self.find("Left-handed", "Toggle").property("checked"))

    def test_switching_the_touchpad_off_has_a_way_back(self):
        self.open()
        self.click("Touchpad")
        device = self.backend.kwin.devices["event5"]
        self.click("Touchpad on")
        self.assertFalse(device["enabled"])
        self.shot("touchpad-off")
        QTest.keyClick(self.window, Qt.Key.Key_Escape)
        self.wait()
        self.assertTrue(device["enabled"])
        self.click("Touchpad on")
        QTest.keyClick(self.window, Qt.Key.Key_Return)
        self.wait()
        self.assertFalse(device["enabled"])

    def test_an_unconfirmed_switch_off_is_undone(self):
        self.open()
        device = self.backend.kwin.devices["event5"]
        self.click("Touchpad")
        self.click("Touchpad on")
        self.assertFalse(device["enabled"])
        self.window.go("Gestures")  # the page goes away with its countdown
        self.wait()
        self.assertTrue(device["enabled"])
        self.backend.switchOff("event5")
        self.backend.settleOff(True)
        self.backend.settleOff(False)  # what happens on quit
        self.assertFalse(device["enabled"])

    def test_restore_touchpad_defaults(self):
        self.open()
        self.backend.kwin.devices["event5"].update(naturalScroll=True, pointerAcceleration=0.7, tapToClick=True)
        self.click("Touchpad")
        self.click("Defaults")
        self.click("Restore")
        device = self.backend.kwin.devices["event5"]
        self.assertEqual((device["naturalScroll"], device["pointerAcceleration"]), (False, 0.0))

    def test_service_switch(self):
        self.open()
        if self.backend.property("daemonRunning"):
            self.skipTest("the real service is running")
        self.click("Turn on now and at login")
        self.enable.assert_called_once()

    def test_damaged_settings_are_kept_and_explained(self):
        path = config.config_path()
        path.parent.mkdir(parents=True)
        path.write_text("{ nope")
        self.open()
        self.shot("damaged")
        self.assertFalse(self.backend.setBinding(0, "tap:4", '{"type": "mute"}'))
        self.assertEqual(path.read_text(), "{ nope")
        self.click("Start over")
        self.assertEqual(config.load(), config.default())
        self.assertEqual(path.with_suffix(".json.broken").read_text(), "{ nope")

    def test_changes_made_elsewhere_show_up(self):
        self.open()
        data = config.default()
        data["profiles"][0]["bindings"]["swipe:3:left"] = {"type": "lock"}
        config.save(data)
        end = time.time() + 3
        while not self.shows("Lock screen") and time.time() < end:
            self.wait(50)
        self.assertTrue(self.shows("Lock screen"))

    def test_export_and_import_with_a_warning_about_commands(self):
        self.open()
        file = QUrl.fromLocalFile(str(self.home / "shared.json"))
        self.backend.setBinding(0, "tap:5", '{"type": "command", "command": "echo hello"}')
        self.backend.exportTo(file)
        self.backend.resetConfig()
        self.assertIsNone(self.binding("tap:5"))
        self.assertEqual(self.backend.inspect(file), "echo hello")
        self.backend.importFrom(file)
        self.assertEqual(self.binding("tap:5")["command"], "echo hello")
        bad = self.home / "bad.json"
        bad.write_text("[]")
        self.assertEqual(self.backend.inspect(QUrl.fromLocalFile(str(bad))), "error")
        self.assertIn("Could not import", self.messages[-1])

    def test_recognised_gestures_light_up(self):
        self.open()
        from glissando import DAEMON_NAME, DAEMON_PATH

        self.bus.emit_signal(None, DAEMON_PATH, DAEMON_NAME, "Triggered", GLib.Variant("(ss)", ("swipe:3:up", "Volume up 2%")))
        # Only the real service may speak for itself: a signal from anyone else is ignored.
        self.wait()
        self.assertFalse(self.shows("Swipe up, 3 fingers: Volume up 2%"))
        self.backend.triggered.emit("swipe:3:up", "Volume up 2%")
        self.wait(150)
        self.assertTrue(self.shows("Swipe up, 3 fingers: Volume up 2%"))


if __name__ == "__main__":
    unittest.main()
