"""Key presses through the desktop portal. Plasma asks the user once, then remembers the answer."""

import logging
import os
import secrets
from pathlib import Path

from gi.repository import Gio, GLib

from . import APP_ID
from .keys import parse

log = logging.getLogger(__name__)
NAME, PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
REMOTE = "org.freedesktop.portal.RemoteDesktop"


def token_path() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state"
    return Path(base) / "glissando" / "keyboard-permission"


class Keyboard:
    def __init__(self, bus: Gio.DBusConnection):
        self.bus = bus
        self.session = None
        self.waiting = None  # the combination to press once the user has allowed it
        self.starting = False
        self._registered = False

    def press(self, keys: str):
        if self.session:
            self._send(keys)
            return
        self.waiting = keys
        if not self.starting:
            self.starting = True
            self._start()

    def _send(self, keys):
        syms = parse(keys)
        for sym, state in [(s, 1) for s in syms] + [(s, 0) for s in reversed(syms)]:
            self.bus.call(NAME, PATH, REMOTE, "NotifyKeyboardKeysym",
                          GLib.Variant("(oa{sv}iu)", (self.session, {}, sym, state)),
                          None, Gio.DBusCallFlags.NONE, 3000, None, self._sent)

    def _sent(self, bus, result):
        try:
            bus.call_finish(result)
        except GLib.Error as e:
            log.error("The key press was refused: %s", e.message)
            self.session = None  # ask for a fresh session next time

    def _fail(self, why):
        log.error("Glissando may not press keys: %s", why)
        self.session = self.waiting = None
        self.starting = False

    def _start(self):
        if not self._registered:  # lets the portal show our name, where it supports that
            self._registered = True
            self.bus.call(NAME, PATH, "org.freedesktop.host.portal.Registry", "Register",
                          GLib.Variant("(sa{sv})", (APP_ID, {})), None, Gio.DBusCallFlags.NONE, 3000, None,
                          lambda bus, r: self._ignore(bus, r))
        self._request("CreateSession", lambda o: GLib.Variant("(a{sv})", (o,)), self._created,
                      session_handle_token=GLib.Variant("s", "glissando" + secrets.token_hex(4)))

    @staticmethod
    def _ignore(bus, result):
        try:
            bus.call_finish(result)
        except GLib.Error:
            pass

    def _created(self, results):
        self._new = results["session_handle"]
        options = {"types": GLib.Variant("u", 1), "persist_mode": GLib.Variant("u", 2)}
        try:
            options["restore_token"] = GLib.Variant("s", token_path().read_text("utf-8").strip())
        except OSError:
            pass
        self._request("SelectDevices", lambda o: GLib.Variant("(oa{sv})", (self._new, o)), self._selected, **options)

    def _selected(self, _results):
        self._request("Start", lambda o: GLib.Variant("(osa{sv})", (self._new, "", o)), self._started)

    def _started(self, results):
        if not results.get("devices", 0) & 1:
            return self._fail("keyboard access was not granted")
        if token := results.get("restore_token"):
            path = token_path()
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(token, "utf-8")
                path.chmod(0o600)
            except OSError as e:
                log.warning("Could not remember the permission: %s", e)
        self.session, self.starting = self._new, False
        self.bus.signal_subscribe(NAME, "org.freedesktop.portal.Session", "Closed", self.session, None,
                                  Gio.DBusSignalFlags.NONE, self._closed)
        keys, self.waiting = self.waiting, None
        if keys:
            self._send(keys)

    def _closed(self, _bus, _sender, path, *_):
        if path == self.session:
            self.session = None

    def _request(self, method, build, then, **options):
        """One portal call. The answer arrives as a signal on a path we choose, so listen before calling."""
        token = "glissando" + secrets.token_hex(8)
        sender = self.bus.get_unique_name()[1:].replace(".", "_")
        path = f"{PATH}/request/{sender}/{token}"
        subscription = 0

        def response(_bus, _sender, _path, _interface, _signal, args):
            self.bus.signal_unsubscribe(subscription)
            code, results = args.unpack()
            if code == 0:
                then(results)
            else:
                self._fail("the request was declined")

        subscription = self.bus.signal_subscribe(
            NAME, "org.freedesktop.portal.Request", "Response", path, None, Gio.DBusSignalFlags.NONE, response)

        def called(bus, result):
            try:
                bus.call_finish(result)
            except GLib.Error as e:
                bus.signal_unsubscribe(subscription)
                self._fail(e.message)

        options["handle_token"] = GLib.Variant("s", token)
        self.bus.call(NAME, PATH, REMOTE, method, build(options), None, Gio.DBusCallFlags.NONE, 10000, None, called)
