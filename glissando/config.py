"""Load, check and save ~/.config/glissando/config.json."""

import copy
import json
import os
import tempfile
from pathlib import Path

from .slots import SLOTS

VERSION = 1
SETTINGS = {  # name: (default, lowest, highest)
    "sensitivity": (1.0, 0.4, 2.5),
    "hold_ms": (500, 200, 2000),
    "edge_mm": (8.0, 3.0, 20.0),
}
EVERYWHERE = "Everywhere"


class ConfigError(ValueError):
    pass


def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "glissando" / "config.json"


def default() -> dict:
    """First-run setup: only gestures KDE leaves free on a stock single-row desktop."""
    return {
        "version": VERSION,
        "enabled": True,
        **{name: spec[0] for name, spec in SETTINGS.items()},
        "profiles": [{"name": EVERYWHERE, "apps": [], "bindings": copy.deepcopy(PRESETS["Media"]["bindings"])}],
    }


def _moving(kind, step, every):
    return {"type": kind, "step": step, "repeat": True, "every": every}


_VOLUME = {"swipe:3:up": _moving("volume-up", 2, 3), "swipe:3:down": _moving("volume-down", 2, 3)}
PRESETS = {
    "Media": {
        "about": "Swipe for volume, tap four fingers to play or pause, slide the left edge for brightness and the top edge to skip.",
        "bindings": {
            **_VOLUME,
            "tap:4": {"type": "play-pause"},
            "edge:left:up": _moving("brightness-up", 3, 3),
            "edge:left:down": _moving("brightness-down", 3, 3),
            "edge:top:left": {"type": "seek-back", "repeat": True, "every": 12},
            "edge:top:right": {"type": "seek-forward", "repeat": True, "every": 12},
        },
    },
    "Windows": {
        "about": "Maximise, minimise and tile windows with three fingers. Best with a single virtual desktop.",
        "bindings": {
            "swipe:3:up": {"type": "window-maximize"},
            "swipe:3:down": {"type": "window-minimize"},
            "swipe:3:left": {"type": "tile-left"},
            "swipe:3:right": {"type": "tile-right"},
            "pinch:4:in": {"type": "show-desktop"},
            "tap:4": {"type": "krunner"},
        },
    },
    "Browsing": {
        "about": "Back, forward, new tab and reopen tab. Made for an app profile such as your browser.",
        "bindings": {
            "swipe:3:left": {"type": "keys", "keys": "Alt+Left"},
            "swipe:3:right": {"type": "keys", "keys": "Alt+Right"},
            "swipe:3:up": {"type": "keys", "keys": "Ctrl+T"},
            "swipe:3:down": {"type": "keys", "keys": "Ctrl+W"},
            "tap:4": {"type": "keys", "keys": "Ctrl+Shift+T"},
        },
    },
}


def _number(value, low, high, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ConfigError(f"{what} must be a number from {low:g} to {high:g}")
    return value


def check_binding(slot_id: str, binding) -> dict:
    from .actions import ACTIONS

    if slot_id not in SLOTS:
        raise ConfigError(f"unknown gesture {slot_id!r}")
    if not isinstance(binding, dict) or not isinstance(binding.get("type"), str) or binding["type"] not in ACTIONS:
        raise ConfigError(f"{slot_id}: unknown action")
    if not isinstance(binding.get("label", ""), str):
        raise ConfigError(f"{slot_id}: label must be text")
    for field in ACTIONS[binding["type"]].fields:
        if field == "step":
            _number(binding.get("step"), 1, 25, f"{slot_id}: step")
        elif not isinstance(binding.get(field), str) or not binding[field].strip():
            raise ConfigError(f"{slot_id}: {field} is missing")
    if binding["type"] == "keys":
        from .keys import parse

        try:
            parse(binding["keys"])
        except ValueError as e:
            raise ConfigError(f"{slot_id}: {e}") from None
    if not isinstance(binding.get("repeat", False), bool):
        raise ConfigError(f"{slot_id}: repeat must be true or false")
    if "every" in binding:
        _number(binding["every"], 1, 40, f"{slot_id}: every")
    return binding


def check(data) -> dict:
    """Return the config with missing settings filled in, or raise ConfigError."""
    if not isinstance(data, dict):
        raise ConfigError("the file does not contain a settings object")
    if data.get("version") != VERSION:
        raise ConfigError(f"unsupported config version {data.get('version')!r}")
    out = {"version": VERSION, "enabled": data.get("enabled", True)}
    if not isinstance(out["enabled"], bool):
        raise ConfigError("enabled must be true or false")
    for name, (standard, low, high) in SETTINGS.items():
        out[name] = _number(data.get(name, standard), low, high, name)
    profiles = data.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ConfigError("profiles is missing")
    out["profiles"] = []
    for i, p in enumerate(profiles):
        if not isinstance(p, dict) or not isinstance(p.get("name"), str) or not isinstance(p.get("bindings"), dict):
            raise ConfigError(f"profile {i + 1} is not valid")
        apps = p.get("apps", [])
        if not isinstance(apps, list) or not all(isinstance(a, str) and a for a in apps) or bool(apps) != (i > 0):
            raise ConfigError(f"profile {i + 1}: only the first profile applies everywhere, the others need an app")
        bindings = {slot: check_binding(slot, b) for slot, b in p["bindings"].items()}
        out["profiles"].append({"name": p["name"], "apps": apps, "bindings": bindings})
    return out


def read(path: Path) -> dict:
    try:
        return check(json.loads(path.read_text("utf-8")))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ConfigError(f"not valid JSON: {e}") from None


def load(path: Path | None = None) -> dict:
    """The saved config, or the defaults when there is none yet. Raises ConfigError if it is damaged."""
    path = path or config_path()
    return read(path) if path.exists() else default()


def save(data: dict, path: Path | None = None) -> None:
    """Write atomically, so the daemon never sees half a file."""
    path = path or config_path()
    data = check(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    target = path.resolve()  # keep a symlinked config (dotfiles repos) a symlink
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".config-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except BaseException:
        os.unlink(tmp)
        raise


class Watch:
    """Calls `changed()` when the config file changes, also when it is a link to a file elsewhere."""

    def __init__(self, changed):
        self.path, self.changed, self.monitors = config_path(), changed, {}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._follow()

    def _follow(self):
        from gi.repository import Gio

        self.files = {str(self.path), str(self.path.resolve())}
        folders = {os.path.dirname(f) for f in self.files}
        for gone in self.monitors.keys() - folders:
            self.monitors.pop(gone).cancel()
        for folder in folders - self.monitors.keys():  # folders, because every save replaces the file
            monitor = Gio.File.new_for_path(folder).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            monitor.connect("changed", self._event)
            self.monitors[folder] = monitor

    def _event(self, _monitor, file, other, _event):
        if self.files & {f.get_path() for f in (file, other) if f}:
            self._follow()  # it may have become a link, or point somewhere else now
            self.changed()


def find_binding(data: dict, slot_id: str, app: str = "") -> dict | None:
    """An app profile wins over "Everywhere", and its "none" switches the gesture off in that app."""
    binding = data["profiles"][0]["bindings"].get(slot_id)
    if app:
        for p in data["profiles"][1:]:
            if app.lower() in (a.lower() for a in p["apps"]) and slot_id in p["bindings"]:
                binding = p["bindings"][slot_id]
                break
    return None if binding is None or binding["type"] == "none" else binding
