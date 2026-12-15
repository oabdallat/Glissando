"""Turn "Ctrl+Shift+Tab" into the X11 keysyms the desktop portal expects."""

MODIFIERS = {"ctrl": 0xFFE3, "shift": 0xFFE1, "alt": 0xFFE9, "meta": 0xFFEB}
_ALIASES = {"control": "ctrl", "super": "meta", "win": "meta", "option": "alt"}
NAMED = {
    "backspace": 0xFF08, "tab": 0xFF09, "return": 0xFF0D, "enter": 0xFF0D, "esc": 0xFF1B, "escape": 0xFF1B,
    "home": 0xFF50, "left": 0xFF51, "up": 0xFF52, "right": 0xFF53, "down": 0xFF54,
    "pgup": 0xFF55, "pageup": 0xFF55, "pgdown": 0xFF56, "pagedown": 0xFF56, "end": 0xFF57,
    "print": 0xFF61, "ins": 0xFF63, "insert": 0xFF63, "menu": 0xFF67, "del": 0xFFFF, "delete": 0xFFFF,
    "space": 0x20, "plus": 0x2B,
    **{f"f{n}": 0xFFBD + n for n in range(1, 25)},
}


def parse(text: str) -> list[int]:
    """Keysyms in the order to press them. Raises ValueError when the combination makes no sense."""
    text = text.strip()
    if text.endswith("++"):  # "Ctrl++"
        text = text[:-1] + "plus"
    parts = [p.strip() for p in text.split("+")] if text != "+" else ["plus"]
    syms = []
    for i, part in enumerate(parts):
        name = _ALIASES.get(part.lower(), part.lower())
        if name in MODIFIERS:
            syms.append(MODIFIERS[name])
            continue
        if i != len(parts) - 1:
            raise ValueError(f"{part!r} is not a modifier key" if part else "there is an empty key")
        if name in NAMED:
            syms.append(NAMED[name])
        elif len(name) == 1 and name.isprintable():
            code = ord(name)
            syms.append(code if code < 0x100 else 0x01000000 | code)
        else:
            raise ValueError(f"unknown key {part!r}" if part else "there is an empty key")
    if len(set(syms)) != len(syms):
        raise ValueError("a key appears twice")
    return syms
