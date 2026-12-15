"""End to end: a virtual touchpad, the real kernel and libinput, and the real daemon. Skipped without /dev/uinput."""

import os
import subprocess
import tempfile
import threading
import time
import unittest
import unittest.mock

from gi.repository import Gio, GLib

import virtualpad
from glissando import config, evdev, kwin
from glissando.slots import SLOTS

BUS_PATH = "/org/kde/KWin/InputDevice/"


def keep_from_kwin(bus, sysname, enabled=False):
    """The desktop must not react to test swipes."""
    try:
        bus.call_sync("org.kde.KWin", BUS_PATH + sysname, "org.freedesktop.DBus.Properties", "Set",
                      GLib.Variant("(ssv)", ("org.kde.KWin.InputDevice", "enabled", GLib.Variant("b", enabled))),
                      None, Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error:
        pass  # not on Plasma


@unittest.skipUnless(virtualpad.available(), "needs write access to /dev/uinput")
class RealDevice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from glissando.daemon import Daemon

        cls.home = tempfile.TemporaryDirectory()
        cls.enterClassContext(unittest.mock.patch.dict(os.environ, XDG_CONFIG_HOME=cls.home.name))
        # The app leaves virtual touchpads alone, and ours is one.
        cls.enterClassContext(unittest.mock.patch.object(kwin, "touchpads_from", lambda values: bool(values.get("touchpad"))))
        before = set(evdev.find_touchpads())
        cls.pad = virtualpad.VirtualPad()
        cls.addClassCleanup(cls.cleanup)
        cls.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        deadline = time.time() + 5
        while not (new := set(evdev.find_touchpads()) - before) and time.time() < deadline:
            time.sleep(0.05)
        cls.path = new.pop()
        time.sleep(0.5)
        keep_from_kwin(cls.bus, os.path.basename(cls.path))
        cls.ran = []
        cls.daemon = Daemon(cls.bus, runner=unittest.mock.Mock(run=cls.ran.append))
        cls.daemon.is_off = lambda sysname: False  # it is off in KWin, see keep_from_kwin
        cls.spin(0.2)

    @classmethod
    def cleanup(cls):
        if hasattr(cls, "daemon"):
            cls.daemon.close()
        cls.pad.close()
        time.sleep(0.3)
        if hasattr(cls, "path") and os.environ.get("XDG_CURRENT_DESKTOP") == "KDE":
            subprocess.run(["kwriteconfig6", "--file", "kcminputrc", "--group", "Libinput", "--group", str(0x1209),
                            "--group", str(0x6C15), "--group", virtualpad.NAME, "--key", "Enabled", "--delete"],
                           env={k: v for k, v in os.environ.items() if k != "XDG_CONFIG_HOME"}, check=False)
        cls.home.cleanup()

    @staticmethod
    def spin(seconds):
        end = time.time() + seconds
        while time.time() < end:
            while GLib.MainContext.default().iteration(False):
                pass
            time.sleep(0.002)

    def perform(self, move, *args):
        """Run a finger movement and return the slots that fired."""
        fired = []
        self.daemon.fire = lambda slot: fired.append(slot)
        for pad in self.daemon.pads.values():
            pad.gestures.fire = pad.contacts.fire = self.daemon.fire
        thread = threading.Thread(target=move, args=args)
        thread.start()
        while thread.is_alive():
            self.spin(0.01)
        self.spin(0.35)
        return fired

    def bind(self, **extra):
        self.daemon.config = {**config.default(), **extra}
        self.daemon.config["profiles"] = [
            {"name": "E", "apps": [], "bindings": {s: {"type": "mute"} for s in SLOTS}}]

    def test_every_kind_of_gesture(self):
        self.bind()
        p = self.pad
        for expected, move, args in (
            ("swipe:3:up", p.swipe, (3, 0, -35)), ("swipe:3:down", p.swipe, (3, 0, 35)),
            ("swipe:3:left", p.swipe, (3, -40, 0)), ("swipe:4:right", p.swipe, (4, 40, 0)),
            ("pinch:2:out", p.pinch, (2, 10, 25)), ("pinch:4:in", p.pinch, (4, 28, 14)),
            ("pinch:4:out", p.pinch, (4, 14, 28)), ("rotate:4:right", p.pinch, (4, 22, 22, 50)),
            ("rotate:2:left", p.pinch, (2, 20, 20, -60)),
            ("hold:3", p.rest, (3, 0.9)), ("hold:4", p.rest, (4, 0.9)),
            ("tap:4", p.rest, (4, 0.08)), ("tap:5", p.rest, (5, 0.08)),
            ("edge:left:up", p.glide, ([(3, 60)], [(3, 30)])), ("edge:right:down", p.glide, ([(117, 20)], [(117, 50)])),
            ("edge:top:left", p.glide, ([(80, 2)], [(40, 2)])),
        ):
            with self.subTest(expected):
                self.assertEqual(self.perform(move, *args), [expected])

    def test_distance_is_in_real_millimetres(self):
        self.bind()
        self.daemon.config["profiles"][0]["bindings"]["swipe:3:up"] = {"type": "volume-up", "step": 2, "repeat": True, "every": 5}
        fired = self.perform(self.pad.swipe, 3, 0, -50)
        # 50 mm of travel: libinput needs a few to recognise the swipe, then 10 for the first step, then one per 5.
        self.assertIn(len(fired), range(6, 10), fired)

    def test_one_finger_does_nothing_in_the_middle(self):
        self.bind()
        self.assertEqual(self.perform(self.pad.glide, [(40, 60)], [(80, 20)]), [])

    def test_pause_lock_and_user_switching(self):
        self.bind()
        bindings = self.daemon.config["profiles"][0]["bindings"]
        bindings["tap:5"] = {"type": "command", "command": "true"}
        self.daemon.locked = True
        self.assertTrue(self.daemon.lookup("tap:4"))   # mute still works on the lock screen
        self.assertIsNone(self.daemon.lookup("tap:5"))  # commands do not
        self.daemon.locked = False
        self.assertTrue(self.daemon.lookup("tap:5"))
        self.daemon.in_front = False
        self.assertIsNone(self.daemon.lookup("tap:4"))
        self.daemon.in_front = True
        self.daemon.config["enabled"] = False
        self.assertEqual(self.perform(self.pad.rest, 4, 0.08), [])

    def test_a_touchpad_that_is_off_does_nothing(self):
        self.bind()
        sysname = os.path.basename(self.path)
        off = type(self.daemon).is_off
        if os.environ.get("XDG_CURRENT_DESKTOP") == "KDE":
            self.assertTrue(off(self.daemon, sysname))
            for enabled in (True, False):  # followed while running
                keep_from_kwin(self.bus, sysname, enabled)
                self.spin(1.1)
                self.assertIs(off(self.daemon, sysname), not enabled)
        fake = {sysname: {"enabled": True, "disableEventsOnExternalMouse": True}}
        with unittest.mock.patch.object(self.daemon.touchpads, "devices", fake), \
                unittest.mock.patch.object(self.daemon.touchpads, "reread"):
            for mouse in (True, False):
                self.daemon.mouse = mouse
                self.assertIs(off(self.daemon, sysname), mouse)
        with unittest.mock.patch.object(self.daemon, "is_off", lambda _s: True):
            self.assertEqual(self.perform(self.pad.rest, 4, 0.08), [])
        self.assertEqual(self.perform(self.pad.rest, 4, 0.08), ["tap:4"])

    def test_a_failing_action_does_not_end_the_gestures(self):
        self.bind()
        with unittest.mock.patch.object(self.daemon.runner, "run", side_effect=TypeError), self.assertLogs("glissando.daemon", "ERROR"):
            type(self.daemon).fire(self.daemon, "tap:4")

    def test_config_is_reloaded_and_a_broken_one_is_survived(self):
        data = config.default()
        data["hold_ms"] = 777
        config.save(data)
        self.spin(0.5)
        self.assertEqual(self.daemon.config["hold_ms"], 777)
        config.config_path().write_text("{ broken")
        self.spin(0.5)
        self.assertEqual(self.daemon.config["hold_ms"], 777)
        self.assertIn("JSON", self.daemon.config_error)
        config.save(data)
        self.spin(0.5)
        self.assertEqual(self.daemon.config_error, "")

    def test_unplug_and_replug(self):
        extra = virtualpad.VirtualPad()
        self.spin(1.5)
        sysname = next(s for s in self.daemon.pads if s != os.path.basename(self.path)
                       and self.daemon.pads[s].name == virtualpad.NAME)
        keep_from_kwin(self.bus, sysname)
        extra.close()
        self.spin(0.5)
        self.assertNotIn(sysname, self.daemon.pads)
        self.assertIn(os.path.basename(self.path), self.daemon.pads)

    def test_only_touchpads_are_opened(self):
        links = [os.readlink(f"/proc/self/fd/{fd}") for fd in os.listdir("/proc/self/fd") if os.path.exists(f"/proc/self/fd/{fd}")]
        opened = {link for link in links if link.startswith("/dev/input/")}
        self.assertTrue(opened)
        self.assertLessEqual(opened, set(evdev.find_touchpads()))


if __name__ == "__main__":
    unittest.main()
