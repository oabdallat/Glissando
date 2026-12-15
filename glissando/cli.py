"""The `glissando` command. Without arguments it opens the window."""

import argparse
import logging
import sys

from . import DAEMON_NAME, DAEMON_PATH, __version__, config


def _doctor():
    from . import service

    results = service.checks()
    for passed, what, fix in results:
        print(f"  {'ok' if passed else 'NO':>2}  {what}" + ("" if passed else f"\n        {fix}"))
    return 0 if all(r[0] for r in results) else 1


def _status():
    from . import service
    from .actions import describe
    from .slots import SLOTS

    data = config.load()
    state = "stopped" if not service.running() else "running" if data["enabled"] else "paused"
    print(f"Glissando {__version__}: {state}")
    for profile in data["profiles"]:
        print(f"\n{profile['name']}")
        for slot, binding in profile["bindings"].items():
            fingers = SLOTS[slot].tab
            where = f"{fingers} fingers: " if fingers.isdigit() else ""
            print(f"  {where + SLOTS[slot].label:<28} {describe(binding)}")
    return 0


def _enabled(value):
    data = config.load()
    data["enabled"] = value
    config.save(data)
    print("Gestures are on" if value else "Gestures are paused")
    return 0


def _monitor():
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    bus.signal_subscribe(DAEMON_NAME, DAEMON_NAME, "Triggered", DAEMON_PATH, None, Gio.DBusSignalFlags.NONE,
                         lambda *a: print("{:<18} {}".format(*a[-1].unpack()), flush=True))
    print("Waiting for gestures. Press Ctrl+C to stop.")
    try:
        GLib.MainLoop().run()
    except KeyboardInterrupt:
        print()
    return 0


def _import_fusuma():
    from . import fusuma, service

    bindings, skipped = fusuma.read()
    if skipped or not bindings:
        print("These would stop working: " + (", ".join(skipped) or "all of them, nothing in its settings could be used"))
        if not sys.stdin.isatty() or input("Switch Fusuma off anyway? [y/N] ").strip().lower() != "y":
            print("Nothing was changed.")
            return 1
    data = config.load()
    if error := service.enable():
        raise OSError(f"Fusuma stays on, because the service did not start: {error}")
    data["profiles"][0]["bindings"].update(bindings)
    config.save(data)
    fusuma.turn_off()
    print(f"Imported {len(bindings)} gestures and switched Fusuma off. Its config file was left in place.")
    if skipped:
        print("Not imported: " + ", ".join(skipped))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="glissando", description="Touchpad gestures and settings for KDE Plasma.")
    parser.add_argument("--version", action="version", version=f"Glissando {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="show every gesture in the log")
    commands = parser.add_subparsers(dest="command", metavar="command")
    for name, text in (
        ("status", "show what is set up"), ("pause", "stop reacting to gestures"), ("resume", "react to gestures again"),
        ("monitor", "print gestures as they happen"), ("doctor", "check that everything works"),
        ("import-fusuma", "take over Fusuma's gestures and switch it off"), ("daemon", "run the background service"),
    ):
        commands.add_parser(name, help=text)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s: %(message)s")
    try:
        match args.command:
            case "daemon":
                from .daemon import main as run
                return run()
            case "status":
                return _status()
            case "pause" | "resume":
                return _enabled(args.command == "resume")
            case "monitor":
                return _monitor()
            case "doctor":
                return _doctor()
            case "import-fusuma":
                return _import_fusuma()
            case _:
                from .ui.app import main as run
                return run()
    except (OSError, ValueError) as e:
        print(f"glissando: {e}", file=sys.stderr)
        return 1
