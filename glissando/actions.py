"""What a gesture can do, and how to do it on Plasma."""

import logging
import subprocess
import threading
from dataclasses import dataclass

from gi.repository import Gio, GLib

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Action:
    label: str
    group: str
    icon: str
    fields: tuple = ()
    shortcut: tuple = ()      # (KGlobalAccel component, action) for actions KDE already has
    repeats: bool = False     # sensible default when the fingers keep moving
    when_locked: bool = False


ACTIONS = {
    "none": Action("Do nothing", "", "action-unavailable-symbolic", when_locked=True),
    "volume-up": Action("Volume up", "Sound", "audio-volume-high-symbolic", ("step",), repeats=True, when_locked=True),
    "volume-down": Action("Volume down", "Sound", "audio-volume-low-symbolic", ("step",), repeats=True, when_locked=True),
    "mute": Action("Mute", "Sound", "audio-volume-muted-symbolic", shortcut=("kmix", "mute"), when_locked=True),
    "mic-mute": Action("Mute microphone", "Sound", "microphone-sensitivity-muted-symbolic", shortcut=("kmix", "mic_mute"), when_locked=True),
    "play-pause": Action("Play or pause", "Media", "media-playback-start-symbolic", shortcut=("mediacontrol", "playpausemedia"), when_locked=True),
    "next-track": Action("Next track", "Media", "media-skip-forward-symbolic", shortcut=("mediacontrol", "nextmedia"), when_locked=True),
    "previous-track": Action("Previous track", "Media", "media-skip-backward-symbolic", shortcut=("mediacontrol", "previousmedia"), when_locked=True),
    "seek-forward": Action("Skip forward", "Media", "media-seek-forward-symbolic", shortcut=("mediacontrol", "seekforwardmedia"), repeats=True, when_locked=True),
    "seek-back": Action("Skip back", "Media", "media-seek-backward-symbolic", shortcut=("mediacontrol", "seekbackwardmedia"), repeats=True, when_locked=True),
    "brightness-up": Action("Brightness up", "Screen", "brightness-high-symbolic", ("step",), repeats=True, when_locked=True),
    "brightness-down": Action("Brightness down", "Screen", "brightness-low-symbolic", ("step",), repeats=True, when_locked=True),
    "zoom-in": Action("Zoom screen in", "Screen", "zoom-in-symbolic", shortcut=("kwin", "view_zoom_in"), repeats=True),
    "zoom-out": Action("Zoom screen out", "Screen", "zoom-out-symbolic", shortcut=("kwin", "view_zoom_out"), repeats=True),
    "screenshot": Action("Screenshot an area", "Screen", "spectacle", shortcut=("org_kde_spectacle_desktop", "RectangularRegionScreenShot")),
    "lock": Action("Lock screen", "Screen", "system-lock-screen-symbolic", shortcut=("ksmserver", "Lock Session")),
    "overview": Action("Overview", "Desktop", "view-grid-symbolic", shortcut=("kwin", "Overview")),
    "grid": Action("Desktop grid", "Desktop", "view-app-grid-symbolic", shortcut=("kwin", "Grid View")),
    "show-desktop": Action("Show desktop", "Desktop", "user-desktop-symbolic", shortcut=("kwin", "Show Desktop")),
    "next-desktop": Action("Next desktop", "Desktop", "go-next-symbolic", shortcut=("kwin", "Switch to Next Desktop")),
    "previous-desktop": Action("Previous desktop", "Desktop", "go-previous-symbolic", shortcut=("kwin", "Switch to Previous Desktop")),
    "launcher": Action("Application launcher", "Desktop", "start-here-kde-symbolic", shortcut=("plasmashell", "activate application launcher")),
    "krunner": Action("KRunner search", "Desktop", "search-symbolic", shortcut=("org_kde_krunner_desktop", "_launch")),
    "window-maximize": Action("Maximise or restore", "Window", "window-maximize-symbolic", shortcut=("kwin", "Window Maximize")),
    "window-minimize": Action("Minimise", "Window", "window-minimize-symbolic", shortcut=("kwin", "Window Minimize")),
    "window-close": Action("Close window", "Window", "window-close-symbolic", shortcut=("kwin", "Window Close")),
    "window-fullscreen": Action("Full screen", "Window", "view-fullscreen-symbolic", shortcut=("kwin", "Window Fullscreen")),
    "tile-left": Action("Tile left", "Window", "go-previous-symbolic", shortcut=("kwin", "Window Quick Tile Left")),
    "tile-right": Action("Tile right", "Window", "go-next-symbolic", shortcut=("kwin", "Window Quick Tile Right")),
    "next-window": Action("Next window", "Window", "go-next-symbolic", shortcut=("kwin", "Walk Through Windows")),
    "kde": Action("Any KDE shortcut", "Custom", "plasma-symbolic", ("component", "action")),
    "keys": Action("Press keys", "Custom", "input-keyboard-symbolic", ("keys",)),
    "app": Action("Open an app", "Custom", "applications-all-symbolic", ("app",)),
    "command": Action("Run a command", "Custom", "utilities-terminal-symbolic", ("command",)),
}


def describe(binding: dict | None) -> str:
    """One short line for lists, notifications and the command line."""
    if not binding:
        return ""
    kind = binding["type"]
    if kind == "kde":
        return binding.get("label") or binding["action"]
    if kind == "keys":
        return f"Press {binding['keys']}"
    if kind == "app":
        return f"Open {binding.get('label') or binding['app'].removesuffix('.desktop')}"
    if kind == "command":
        return f"Run {binding['command']}"
    text = ACTIONS[kind].label
    return f"{text} {binding['step']:g}%" if "step" in binding and "step" in ACTIONS[kind].fields else text


class Volume:
    """Changes the default output with wpctl. Fast swipes are merged, so they never queue up."""

    def __init__(self, show):
        self.show = show
        self._pending = 0.0
        self._busy = False
        self._lock = threading.Lock()

    def change(self, percent):
        with self._lock:
            self._pending += percent
            if self._busy:
                return
            self._busy = True
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        while True:
            with self._lock:
                delta, self._pending = self._pending, 0.0
                if not delta:
                    self._busy = False
                    return
            try:
                self.show(self._apply(delta))
            except (OSError, ValueError, IndexError, subprocess.SubprocessError) as e:
                log.error("Could not change the volume: %s", e)

    @staticmethod
    def _apply(delta):
        def wpctl(*args):
            return subprocess.run(["wpctl", *args], capture_output=True, text=True, check=True, timeout=3).stdout

        sink = "@DEFAULT_AUDIO_SINK@"
        words = wpctl("get-volume", sink).split()  # "Volume: 0.45 [MUTED]"
        current = float(words[1]) * 100
        # Never push past 100 %, but leave a level the user boosted on purpose where it is.
        target = max(0.0, min(current + delta, max(current, 100.0)))
        if delta > 0 and "[MUTED]" in words:
            wpctl("set-mute", sink, "0")
        wpctl("set-volume", sink, f"{target / 100:.3f}")
        return round(target)


class Runner:
    """Carries out bindings. Only ever called from the GLib main loop."""

    def __init__(self, bus: Gio.DBusConnection, keyboard):
        self.bus, self.keyboard = bus, keyboard
        self.volume = Volume(lambda level: self._call(
            "org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService", "volumeChanged",
            GLib.Variant("(i)", (level,))))

    def run(self, binding: dict):
        kind = binding["type"]
        action = ACTIONS[kind]
        if action.shortcut:
            self._shortcut(*action.shortcut)
        elif kind in ("volume-up", "volume-down"):
            self.volume.change(binding["step"] if kind == "volume-up" else -binding["step"])
        elif kind in ("brightness-up", "brightness-down"):
            change = binding["step"] / 100 * (1 if kind == "brightness-up" else -1)
            self._call("org.kde.ScreenBrightness", "/org/kde/ScreenBrightness", "org.kde.ScreenBrightness",
                       "AdjustBrightnessRatio", GLib.Variant("(du)", (change, 0)))
        elif kind == "kde":
            self._shortcut(binding["component"], binding["action"])
        elif kind == "keys":
            self.keyboard.press(binding["keys"])
        elif kind == "app":
            self._open(binding["app"])
        elif kind == "command":
            self._spawn(["/bin/sh", "-c", binding["command"]])

    def _shortcut(self, component, action):
        path = "/component/" + "".join(c if c.isascii() and c.isalnum() else "_" for c in component)
        self._call("org.kde.kglobalaccel", path, "org.kde.kglobalaccel.Component", "invokeShortcut",
                   GLib.Variant("(s)", (action,)))

    def _call(self, name, path, interface, method, args):
        def done(bus, result):
            try:
                bus.call_finish(result)
            except GLib.Error as e:
                log.error("%s.%s failed: %s", interface, method, e.message)

        self.bus.call(name, path, interface, method, args, None, Gio.DBusCallFlags.NONE, 3000, None, done)

    def _open(self, desktop_id):
        # KDE's own launcher gives the app its own scope and the right to take focus.
        self._spawn(["kstart", "--application", desktop_id.removesuffix(".desktop")])

    @staticmethod
    def _spawn(argv):
        try:
            process = subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL)
        except OSError as e:
            log.error("Could not run %s: %s", argv[0], e)
            return
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, process.pid, lambda *_: None)  # reap it
