"""The systemd user service, and the checks behind `glissando doctor`."""

import os
import shutil
import subprocess

from . import evdev, fusuma

UNIT = "glissando.service"


def _systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args, UNIT], capture_output=True, text=True, check=False)


def installed() -> bool:
    return _systemctl("cat").returncode == 0


def running() -> bool:
    return _systemctl("is-active").stdout.strip() == "active"


def enable() -> str:
    """Start now and at every login. Returns an error message, or "" when it worked."""
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    if not installed():
        return "Glissando is not installed, this copy runs from its source folder. " \
               "Install it, or try it with: python3 -m glissando daemon"
    result = _systemctl("enable", "--now")
    return "" if result.returncode == 0 else result.stderr.strip() or "systemd could not start the service"


def checks() -> list[tuple[bool, str, str]]:
    """(passed, what was checked, how to fix it)"""
    pads = evdev.find_touchpads()
    readable = [p for p in pads if os.access(p, os.R_OK)]
    return [
        (bool(pads), "A touchpad is connected", "No touchpad was found by udev."),
        (bool(pads) and len(readable) == len(pads), "Glissando may read the touchpad",
         "Install the udev rule (the package does this), then log out and in again or restart."),
        (os.environ.get("XDG_SESSION_TYPE") == "wayland" and "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", ""),
         "Plasma is running on Wayland", "Glissando is made for KDE Plasma 6 on Wayland."),
        (shutil.which("wpctl") is not None, "Volume control is available", "Install WirePlumber (it provides wpctl)."),
        (running(), "The gesture service is running", "Run: systemctl --user enable --now glissando.service"),
        (not fusuma.running(), "No other gesture tool is in the way",
         "Fusuma is running too, so gestures may happen twice. Run: glissando import-fusuma"),
    ]
