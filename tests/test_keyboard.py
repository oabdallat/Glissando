"""Key presses against a stand-in for the desktop portal, on a private bus. The real one asks the user."""

import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from gi.repository import Gio, GLib

from glissando import keyboard

PORTAL = """<node><interface name="org.freedesktop.portal.RemoteDesktop">
<method name="CreateSession"><arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method>
<method name="SelectDevices"><arg type="o" direction="in"/><arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method>
<method name="Start"><arg type="o" direction="in"/><arg type="s" direction="in"/><arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method>
<method name="NotifyKeyboardKeysym"><arg type="o" direction="in"/><arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="in"/></method>
</interface></node>"""


def wait_for(condition, seconds=3):
    end = time.time() + seconds
    while not condition() and time.time() < end:
        GLib.MainContext.default().iteration(False)
        time.sleep(0.001)
    return condition()


@unittest.skipUnless(shutil.which("dbus-daemon"), "needs dbus-daemon")
class PortalTest(unittest.TestCase):
    def setUp(self):
        self.testbus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
        self.testbus.up()
        self.addCleanup(self.testbus.stop)

        def connect():
            return Gio.DBusConnection.new_for_address_sync(
                self.testbus.get_bus_address(),
                Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

        self.server, self.client = connect(), connect()
        self.addCleanup(self.server.close_sync)
        self.addCleanup(self.client.close_sync)
        self.calls, self.pressed, self.allow = [], [], True
        self.server.call_sync("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "RequestName",
                              GLib.Variant("(su)", (keyboard.NAME, 4)), None, Gio.DBusCallFlags.NONE, -1, None)
        self.server.register_object(keyboard.PATH, Gio.DBusNodeInfo.new_for_xml(PORTAL).interfaces[0], self.handle, None, None)
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.enterContext(mock.patch.dict(os.environ, XDG_STATE_HOME=state.name))
        self.keyboard = keyboard.Keyboard(self.client)

    def handle(self, _bus, sender, _path, _interface, method, args, invocation):
        if method == "NotifyKeyboardKeysym":
            self.pressed.append(args.unpack()[2:])
            invocation.return_value(None)
            return
        options = args.unpack()[-1]
        self.calls.append((method, options))
        request = f"{keyboard.PATH}/request/{sender[1:].replace('.', '_')}/{options['handle_token']}"
        results = {}
        if method == "CreateSession":
            results = {"session_handle": GLib.Variant("s", "/session/1")}
        elif method == "Start":
            results = {"devices": GLib.Variant("u", 1), "restore_token": GLib.Variant("s", "remember-me")}
        code = 0 if self.allow or method != "Start" else 1
        invocation.return_value(GLib.Variant("(o)", (request,)))
        self.server.emit_signal(sender, request, "org.freedesktop.portal.Request", "Response",
                                GLib.Variant("(ua{sv})", (code, results)))

    def test_presses_and_releases_in_order_and_asks_once(self):
        self.keyboard.press("Ctrl+Tab")
        self.assertTrue(wait_for(lambda: len(self.pressed) == 4))
        self.assertEqual(self.pressed, [(0xFFE3, 1), (0xFF09, 1), (0xFF09, 0), (0xFFE3, 0)])
        self.keyboard.press("a")
        self.assertTrue(wait_for(lambda: len(self.pressed) == 6))
        self.assertEqual([c[0] for c in self.calls], ["CreateSession", "SelectDevices", "Start"])
        self.assertEqual(self.calls[1][1]["types"], 1)  # keyboard only, never the pointer or screen

    def test_permission_is_remembered(self):
        self.keyboard.press("a")
        wait_for(lambda: len(self.pressed) == 2)
        self.assertEqual(keyboard.token_path().stat().st_mode & 0o777, 0o600)
        again = keyboard.Keyboard(self.client)
        self.calls.clear()
        again.press("b")
        self.assertTrue(wait_for(lambda: len(self.pressed) == 4))
        self.assertEqual(self.calls[1][1]["restore_token"], "remember-me")

    def test_refusal_presses_nothing_and_can_be_retried(self):
        self.allow = False
        with self.assertLogs("glissando.keyboard", "ERROR"):
            self.keyboard.press("a")
            wait_for(lambda: not self.keyboard.starting)
        self.assertEqual(self.pressed, [])
        self.allow = True
        self.keyboard.press("b")
        self.assertTrue(wait_for(lambda: len(self.pressed) == 2))

    def test_a_closed_session_is_opened_again(self):
        self.keyboard.press("a")
        wait_for(lambda: self.keyboard.session)
        self.server.emit_signal(None, "/session/1", "org.freedesktop.portal.Session", "Closed", GLib.Variant("(a{sv})", ({},)))
        self.assertTrue(wait_for(lambda: self.keyboard.session is None))
        self.keyboard.press("b")
        self.assertTrue(wait_for(lambda: len(self.pressed) == 4))


if __name__ == "__main__":
    unittest.main()
