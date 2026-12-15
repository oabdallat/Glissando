#!/usr/bin/env python3
"""Draws the Glissando logo files: three fingers gliding up, each a step higher, like notes in a run.
Change a number, run this from anywhere, and every version is redrawn."""

import math
from pathlib import Path

INK, CORAL, CREAM = "#1B2033", "#FF6A4D", "#FFF3EA"
FINGERS = [(68, 206, 130), (128, 196, 98), (188, 186, 66)]  # x, start and end of the glide
TAIL, TIP, HOLE = 7, 26, 16


def glide(x, start, end):
    """The outline around a small circle and a large one above it."""
    lean = math.asin((TIP - TAIL) / (start - end))
    c, s = math.cos(lean), math.sin(lean)
    return (f"M{x - TAIL * c:.1f} {start - TAIL * s:.1f}A{TAIL} {TAIL} 0 0 0 {x + TAIL * c:.1f} {start - TAIL * s:.1f}"
            f"L{x + TIP * c:.1f} {end - TIP * s:.1f}A{TIP} {TIP} 0 1 0 {x - TIP * c:.1f} {end - TIP * s:.1f}Z")


def hole(x, end):
    return f"M{x - HOLE} {end}a{HOLE} {HOLE} 0 1 0 {2 * HOLE} 0a{HOLE} {HOLE} 0 1 0 -{2 * HOLE} 0Z"


def svg(body, size=256):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">'
            f"<title>Glissando</title>{body}</svg>\n")


solid = "".join(glide(*f) for f in FINGERS)
cut = "".join(glide(*f) + hole(f[0], f[2]) for f in FINGERS)
tips = "".join(f'<circle fill="{CREAM}" cx="{x}" cy="{end}" r="{HOLE}"/>' for x, _, end in FINGERS)
icon = svg(f'<rect x="12" y="12" width="232" height="232" rx="56" fill="{INK}"/><path fill="{CORAL}" d="{solid}"/>{tips}')
symbolic = svg('<style>.ColorScheme-Text{color:#232629}</style><path class="ColorScheme-Text" fill="currentColor" '
               f'fill-rule="evenodd" transform="translate(-1.6 -1.6) scale(.075)" d="{cut}"/>', 16)

root = Path(__file__).resolve().parent.parent
for path, text in {
    "assets/glissando.svg": icon,
    "assets/glissando-mark.svg": svg(f'<path fill="{CORAL}" fill-rule="evenodd" d="{cut}"/>'),
    "assets/glissando-mono.svg": svg(f'<path fill-rule="evenodd" d="{cut}"/>'),
    "assets/glissando-symbolic.svg": symbolic,
    "glissando/ui/qml/logo.svg": icon,
}.items():
    (root / path).write_text(text)
