"""Raw finger positions from a touchpad's event device."""

import array
import errno
import fcntl
import os
import struct

_EVENT = struct.Struct("@llHHi")
EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
SYN_REPORT, SYN_DROPPED = 0, 3
BTN_LEFT, BTN_MIDDLE = 0x110, 0x112
MT_SLOT, MT_X, MT_Y, MT_TOOL, MT_ID = 0x2F, 0x35, 0x36, 0x37, 0x39
TOOL_PALM = 2


def _ior(number, size):
    return 2 << 30 | size << 16 | ord("E") << 8 | number


def _absinfo(fd, code):
    """(value, minimum, maximum, fuzz, flat, resolution)"""
    return struct.unpack("6i", fcntl.ioctl(fd, _ior(0x40 + code, 24), bytes(24)))


def is_touchpad(path: str) -> bool:
    """Asks udev's own classification, so no device has to be opened to find out."""
    try:
        number = os.stat(path).st_rdev
        with open(f"/run/udev/data/c{os.major(number)}:{os.minor(number)}", encoding="utf-8") as f:
            return any(line.strip() == "E:ID_INPUT_TOUCHPAD=1" for line in f)
    except OSError:
        return False


def find_touchpads() -> list[str]:
    try:
        names = [n for n in os.listdir("/dev/input") if n.startswith("event")]
    except OSError:
        return []
    return [p for p in (f"/dev/input/{n}" for n in sorted(names, key=lambda n: int(n[5:]))) if is_touchpad(p)]


def mouse_connected() -> bool:
    """A USB or Bluetooth mouse, which is what libinput counts as external."""
    try:
        names = [n for n in os.listdir("/run/udev/data") if n.startswith("c13:")]
    except OSError:
        return False
    for name in names:
        try:
            with open(f"/run/udev/data/{name}", encoding="utf-8") as f:
                lines = set(f.read().splitlines())
        except OSError:
            continue  # unplugged in between
        if "E:ID_INPUT_MOUSE=1" in lines and "E:ID_INPUT_POINTINGSTICK=1" not in lines and lines & {"E:ID_BUS=usb", "E:ID_BUS=bluetooth"}:
            return True
    return False


class ContactReader:
    """Reads one touchpad. `read()` returns a list of ("frame", seconds, {id: (x_mm, y_mm)}) and ("click",)."""

    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            slot = _absinfo(self.fd, MT_SLOT)
            x, y = _absinfo(self.fd, MT_X), _absinfo(self.fd, MT_Y)
            if slot[2] < 1 or x[2] <= x[1] or y[2] <= y[1]:
                raise OSError(errno.ENOTSUP, "no multitouch support", path)
            self.slots = slot[2] + 1
            self.x0, self.y0 = x[1], y[1]
            # Devices that do not report a resolution are assumed to be 100 mm wide.
            self.rx = x[5] or (x[2] - x[1]) / 100
            self.ry = y[5] or self.rx
            self.width, self.height = (x[2] - x[1]) / self.rx, (y[2] - y[1]) / self.ry
            self._resync()
        except OSError:
            self.close()
            raise
        self._dropped = self._clicked = False

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def _resync(self):
        """Read the full state from the kernel: at start, and after it dropped events."""
        self.slot = min(max(_absinfo(self.fd, MT_SLOT)[0], 0), self.slots - 1)
        columns = {}
        for code in (MT_ID, MT_X, MT_Y, MT_TOOL):
            buffer = array.array("i", [code] + [0] * self.slots)
            try:
                fcntl.ioctl(self.fd, _ior(0x0A, len(buffer) * 4), buffer)
            except OSError:
                buffer = array.array("i", [code] + [0] * self.slots)
            columns[code] = buffer[1:]
        self.state = [
            {code: columns[code][i] for code in columns} for i in range(self.slots)
        ]

    def contacts(self):
        return {
            s[MT_ID]: ((s[MT_X] - self.x0) / self.rx, (s[MT_Y] - self.y0) / self.ry)
            for s in self.state if s[MT_ID] >= 0 and s[MT_TOOL] != TOOL_PALM
        }

    def read(self):
        out = []
        while True:
            try:
                data = os.read(self.fd, _EVENT.size * 64)
            except BlockingIOError:
                return out
            if not data:
                raise OSError(errno.ENODEV, "touchpad is gone", self.path)
            for sec, usec, kind, code, value in _EVENT.iter_unpack(data):
                if kind == EV_SYN and code == SYN_DROPPED:
                    self._dropped = True
                elif kind == EV_SYN and code == SYN_REPORT:
                    if self._dropped:
                        self._dropped = False
                        self._resync()
                    out.append(("frame", sec + usec / 1e6, self.contacts()))
                    if self._clicked:  # after the frame, so a finger that lands and clicks at once is known
                        self._clicked = False
                        out.append(("click",))
                elif self._dropped:
                    continue
                elif kind == EV_ABS and code == MT_SLOT:
                    self.slot = min(max(value, 0), self.slots - 1)
                elif kind == EV_ABS and code in (MT_ID, MT_X, MT_Y, MT_TOOL):
                    self.state[self.slot][code] = value
                elif kind == EV_KEY and BTN_LEFT <= code <= BTN_MIDDLE and value == 1:
                    self._clicked = True
