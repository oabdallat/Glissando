"""Every gesture Glissando can recognise. A slot id such as "swipe:3:up" is the key used in the config."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    id: str
    tab: str
    label: str
    moving: bool  # the fingers travel, so the action can repeat along the way


def _build():
    slots = []
    for fingers in (3, 4):
        tab = str(fingers)
        slots += [Slot(f"swipe:{fingers}:{d}", tab, f"Swipe {d}", True) for d in ("up", "down", "left", "right")]
    for fingers in (2, 3, 4):
        tab = str(fingers)
        slots += [
            Slot(f"pinch:{fingers}:in", tab, "Pinch in", True),
            Slot(f"pinch:{fingers}:out", tab, "Spread out", True),
            Slot(f"rotate:{fingers}:left", tab, "Rotate left", True),
            Slot(f"rotate:{fingers}:right", tab, "Rotate right", True),
        ]
    slots += [Slot(f"hold:{f}", str(f), "Press and hold", False) for f in (3, 4)]
    slots += [Slot("tap:4", "4", "Tap", False), Slot("tap:5", "5", "Tap", False)]
    slots += [
        Slot("edge:left:up", "edges", "Left edge, slide up", True),
        Slot("edge:left:down", "edges", "Left edge, slide down", True),
        Slot("edge:right:up", "edges", "Right edge, slide up", True),
        Slot("edge:right:down", "edges", "Right edge, slide down", True),
        Slot("edge:top:left", "edges", "Top edge, slide left", True),
        Slot("edge:top:right", "edges", "Top edge, slide right", True),
    ]
    return {s.id: s for s in slots}


SLOTS = _build()

# What KWin 6 itself does with the same fingers (virtualdesktops.cpp, overvieweffect.cpp, zoom.cpp).
# KWin has no setting to turn these off, so the interface warns instead.
_DESKTOPS = "KDE also switches virtual desktops with this swipe"
_ROWS = "KDE also moves between rows of virtual desktops with this swipe"
_ZOOM = "KDE also zooms the screen with this pinch"
_APPS = "Apps also see this one, for example to zoom a page"
KWIN_USES = {
    "swipe:3:left": _DESKTOPS, "swipe:3:right": _DESKTOPS,
    "swipe:4:left": _DESKTOPS, "swipe:4:right": _DESKTOPS,
    "swipe:3:up": _ROWS, "swipe:3:down": _ROWS,
    "swipe:4:up": "KDE also opens the Overview with this swipe",
    "swipe:4:down": "KDE also opens the desktop grid with this swipe",
    "pinch:3:in": _ZOOM, "pinch:3:out": _ZOOM,
    "pinch:2:in": _APPS, "pinch:2:out": _APPS,
    "rotate:2:left": _APPS, "rotate:2:right": _APPS,
}


def conflict(slot_id: str, desktops: int, rows: int) -> str:
    """The warning to show for a slot, or "" when KDE leaves those fingers alone on this setup."""
    text = KWIN_USES.get(slot_id, "")
    if (text == _DESKTOPS and desktops <= rows) or (text == _ROWS and rows < 2):
        return ""
    return text
