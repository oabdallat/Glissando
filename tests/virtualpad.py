"""A touchpad made with uinput, so tests go through the real kernel and the real libinput."""

import fcntl
import math
import os
import struct
import time

UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_ABSBIT, UI_SET_PROPBIT = (0x40045564, 0x40045565, 0x40045567, 0x4004556E)
UI_DEV_SETUP, UI_ABS_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x401C5504, 0x5501, 0x5502
NAME = "Glissando Test Touchpad"
WIDTH, HEIGHT, RES, SLOTS = 120, 75, 20, 5


def available():
    return os.access("/dev/uinput", os.W_OK)


class VirtualPad:
    def __init__(self):
        self.fd = os.open("/dev/uinput", os.O_WRONLY)
        for bit in (0, 1, 3):
            fcntl.ioctl(self.fd, UI_SET_EVBIT, bit)
        for key in (0x110, 0x14A, 0x145, 0x14D, 0x14E, 0x14F, 0x148):
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, key)
        fcntl.ioctl(self.fd, UI_SET_PROPBIT, 0)  # pointer
        fcntl.ioctl(self.fd, UI_SET_PROPBIT, 2)  # buttonpad
        for code, top, res in (
            (0x00, WIDTH * RES, RES), (0x01, HEIGHT * RES, RES), (0x2F, SLOTS - 1, 0),
            (0x35, WIDTH * RES, RES), (0x36, HEIGHT * RES, RES), (0x39, 65535, 0),
        ):
            fcntl.ioctl(self.fd, UI_SET_ABSBIT, code)
            fcntl.ioctl(self.fd, UI_ABS_SETUP, struct.pack("H2x6i", code, 0, 0, top, 0, 0, res))
        fcntl.ioctl(self.fd, UI_DEV_SETUP, struct.pack("4H80sI", 3, 0x1209, 0x6C15, 1, NAME.encode(), 0))
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        self.next_id = 1
        self.down = {}

    def close(self):
        fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        os.close(self.fd)

    def _emit(self, kind, code, value):
        os.write(self.fd, struct.pack("@llHHi", 0, 0, kind, code, value))

    def put(self, points):
        """Set the fingers on the pad: a list of (x, y) in mm, one per slot."""
        before = len(self.down)
        for slot, (x, y) in enumerate(points):
            self._emit(3, 0x2F, slot)
            if slot not in self.down:
                self.down[slot] = self.next_id
                self._emit(3, 0x39, self.next_id)
                self.next_id += 1
            self._emit(3, 0x35, round(x * RES))
            self._emit(3, 0x36, round(y * RES))
        for slot in [s for s in self.down if s >= len(points)]:
            self._emit(3, 0x2F, slot)
            self._emit(3, 0x39, -1)
            del self.down[slot]
        if points:
            self._emit(3, 0, round(points[0][0] * RES))
            self._emit(3, 1, round(points[0][1] * RES))
        if before != len(points):
            tools = {1: 0x145, 2: 0x14D, 3: 0x14E, 4: 0x14F, 5: 0x148}
            for n, key in tools.items():
                self._emit(1, key, int(n == len(points)))
            self._emit(1, 0x14A, int(bool(points)))
        self._emit(0, 0, 0)

    def glide(self, start, end, seconds=0.35):
        """Move every finger from its start to its end point, then lift."""
        steps = max(2, round(seconds / 0.008))
        for i in range(steps + 1):
            t = i / steps
            self.put([(a + (c - a) * t, b + (d - b) * t) for (a, b), (c, d) in zip(start, end)])
            time.sleep(0.008)
        self.lift()

    def swipe(self, fingers, dx, dy, seconds=0.35):
        row = [(60 - dx / 2 + (i - (fingers - 1) / 2) * 16, 37 - dy / 2 + (i % 2) * 3) for i in range(fingers)]
        self.glide(row, [(x + dx, y + dy) for x, y in row], seconds)

    def pinch(self, fingers, r0, r1, turn=0, seconds=0.5):
        def ring(r, degrees):
            return [(60 + r * math.cos(a), 37 + r * math.sin(a))
                    for a in (math.radians(degrees + i * 360 / fingers) for i in range(fingers))]
        steps = round(seconds / 0.008)
        for i in range(steps + 1):
            t = i / steps
            self.put(ring(r0 + (r1 - r0) * t, 20 + turn * t))
            time.sleep(0.008)
        self.lift()

    def rest(self, fingers, seconds):
        self.put([(60 + (i - (fingers - 1) / 2) * 16, 37 + (i % 2) * 3) for i in range(fingers)])
        time.sleep(seconds)
        self.lift()

    def lift(self):
        self.put([])
        time.sleep(0.05)
