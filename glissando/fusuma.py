"""Bring gestures over from Fusuma, the tool many people used before."""

import os
import re
import signal
import subprocess
from pathlib import Path

UNIT = "app-fusuma@autostart.service"
_WAYS = {"swipe": {"up": "up", "down": "down", "left": "left", "right": "right"},
         "pinch": {"in": "in", "out": "out"},
         "rotate": {"counterclockwise": "left", "clockwise": "right"}}


def config_file() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "fusuma" / "config.yml"


def autostart_file() -> Path:
    return config_file().parents[1] / "autostart" / "fusuma.desktop"


def is_fusuma(argv: list[bytes]) -> bool:
    """`fusuma`, or Ruby running it. Not an editor that has a file of that name open."""
    names = [os.path.basename(a) for a in argv]
    return names[0] == b"fusuma" or (names[0].startswith(b"ruby") and b"fusuma" in names[1:3])


def processes() -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                if entry.stat().st_uid == os.getuid() and is_fusuma((entry / "cmdline").read_bytes().split(b"\0")):
                    found.append(int(entry.name))
            except OSError:
                continue  # it has just ended
    return found


def running() -> bool:
    return bool(processes())


def _action(command: str, repeat: bool) -> dict:
    """Recognise the usual volume commands. Anything else is kept as it is."""
    volume = re.fullmatch(r"\s*wpctl set-volume\s+(?:-l\s+[\d.]+\s+)?@DEFAULT_(?:AUDIO_)?SINK@\s+(\d+)%([+-])\s*(?:-l\s+[\d.]+\s*)?", command)
    if volume and 1 <= int(volume[1]) <= 25:
        kind = "volume-up" if volume[2] == "+" else "volume-down"
        # Fusuma repeats on a timer, Glissando by distance, where small steps feel smoother.
        return {"type": kind, "step": 2, "repeat": True, "every": 3} if repeat else {"type": kind, "step": int(volume[1])}
    return {"type": "command", "command": command, **({"repeat": True, "every": 10} if repeat else {})}


def _command(node):
    """(command, repeats) for one direction, or None when there is nothing usable."""
    if not isinstance(node, dict):
        return None
    for event, repeat in ((None, False), ("update", True), ("end", False), ("begin", False)):
        part = node if event is None else node.get(event)
        if isinstance(part, dict) and isinstance(part.get("command"), str) and part["command"].strip():
            return part["command"], repeat
    return None


def convert(data) -> tuple[dict, list[str]]:
    """Turn parsed Fusuma settings into bindings, plus the names of entries that have no counterpart."""
    from .slots import SLOTS

    bindings, skipped = {}, []
    for kind, fingers_map in (data.items() if isinstance(data, dict) else ()):
        if kind in ("threshold", "interval", "plugin", "context"):
            continue
        if not isinstance(fingers_map, dict):
            skipped.append(str(kind))
            continue
        for fingers, node in fingers_map.items():
            if kind == "hold":
                entries = {f"hold:{fingers}": node}
            else:
                entries = {f"{kind}:{fingers}:{_WAYS.get(kind, {}).get(way, way)}": n
                           for way, n in (node.items() if isinstance(node, dict) else ())}
            for slot, entry in entries.items():
                found = _command(entry)
                if slot in SLOTS and found:
                    bindings[slot] = _action(*found)
                else:
                    skipped.append(slot)
    return bindings, skipped


def read() -> tuple[dict, list[str]]:
    import yaml

    try:
        return convert(yaml.safe_load(config_file().read_text("utf-8")))
    except yaml.YAMLError as e:
        raise ValueError(f"Fusuma's config cannot be read: {e}") from None


def turn_off():
    """Stop Fusuma and its autostart entry. The entry stays on disk, marked hidden, so it can be undone."""
    entry = autostart_file()
    if entry.exists():
        text = entry.read_text("utf-8")
        if not re.search(r"(?m)^Hidden=true$", text):
            entry.write_text(re.sub(r"(?m)^\[Desktop Entry\]$", "[Desktop Entry]\nHidden=true", text, count=1), "utf-8")
    subprocess.run(["systemctl", "--user", "stop", UNIT], capture_output=True, check=False)
    for pid in processes():  # started by hand
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
