"""The small part of libinput that Glissando needs: multi-finger gestures from touchpads.

Uses the same library as the compositor, so a swipe here is a swipe there. Only touchpads are ever
opened. Every other device, keyboards included, is refused in `_open`.
"""

import ctypes as C
import errno
import os
from dataclasses import dataclass

from .evdev import is_touchpad

DEVICE_ADDED, DEVICE_REMOVED = 1, 2
SWIPE_BEGIN, SWIPE_UPDATE, SWIPE_END = 800, 801, 802
PINCH_BEGIN, PINCH_UPDATE, PINCH_END = 803, 804, 805
HOLD_BEGIN, HOLD_END = 806, 807
# libinput normalises movement to a 1000 dpi device and slows touchpads by 0.2968 (TP_MAGIC_SLOWDOWN),
# even in the "unaccelerated" values. tests/test_device.py measures this against the real library.
MM_PER_UNIT = 25.4 / 1000 / 0.2968

_OPEN = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
_CLOSE = C.CFUNCTYPE(None, C.c_int, C.c_void_p)


class _Interface(C.Structure):
    _fields_ = [("open_restricted", _OPEN), ("close_restricted", _CLOSE)]


@dataclass
class Event:
    type: int
    sysname: str
    name: str = ""
    fingers: int = 0
    dx: float = 0.0
    dy: float = 0.0
    scale: float = 1.0
    angle: float = 0.0


def _library():
    lib, udev = C.CDLL("libinput.so.10"), C.CDLL("libudev.so.1")
    pointer, gesture = C.c_void_p, "libinput_event_gesture_"
    for name, result, args in (
        ("libinput_udev_create_context", pointer, [C.POINTER(_Interface), pointer, pointer]),
        ("libinput_udev_assign_seat", C.c_int, [pointer, C.c_char_p]),
        ("libinput_get_fd", C.c_int, [pointer]),
        ("libinput_dispatch", C.c_int, [pointer]),
        ("libinput_get_event", pointer, [pointer]),
        ("libinput_event_get_type", C.c_int, [pointer]),
        ("libinput_event_get_device", pointer, [pointer]),
        ("libinput_event_get_gesture_event", pointer, [pointer]),
        ("libinput_event_destroy", None, [pointer]),
        ("libinput_device_get_sysname", C.c_char_p, [pointer]),
        ("libinput_device_get_name", C.c_char_p, [pointer]),
        ("libinput_unref", pointer, [pointer]),
        (gesture + "get_finger_count", C.c_int, [pointer]),
        (gesture + "get_dx_unaccelerated", C.c_double, [pointer]),
        (gesture + "get_dy_unaccelerated", C.c_double, [pointer]),
        (gesture + "get_scale", C.c_double, [pointer]),
        (gesture + "get_angle_delta", C.c_double, [pointer]),
    ):
        function = getattr(lib, name)
        function.restype, function.argtypes = result, args
    udev.udev_new.restype = pointer
    udev.udev_unref.argtypes = [pointer]
    udev.udev_unref.restype = pointer
    return lib, udev


def _open(path, flags, _data):
    if not is_touchpad(os.fsdecode(path)):
        return -errno.EACCES
    try:
        return os.open(path, flags | os.O_CLOEXEC)
    except OSError as e:
        return -(e.errno or errno.EIO)


def _close(fd, _data):
    os.close(fd)


class Libinput:
    """Follows touchpads as they come and go. Poll `fd`, then iterate `events()`."""

    def __init__(self):
        self._lib, self._udev_lib = _library()
        self._interface = _Interface(_OPEN(_open), _CLOSE(_close))  # must outlive the context
        self._udev = self._udev_lib.udev_new()
        self._li = self._lib.libinput_udev_create_context(C.byref(self._interface), None, self._udev)
        seat = os.environ.get("XDG_SEAT") or "seat0"
        if not self._li or self._lib.libinput_udev_assign_seat(self._li, seat.encode()) != 0:
            raise OSError("libinput could not start")
        self.fd = self._lib.libinput_get_fd(self._li)

    def close(self):
        if self._li:
            self._lib.libinput_unref(self._li)
            self._udev_lib.udev_unref(self._udev)
            self._li = None

    def events(self):
        self._lib.libinput_dispatch(self._li)
        while raw := self._lib.libinput_get_event(self._li):
            try:
                event = self._convert(raw)
            finally:
                self._lib.libinput_event_destroy(raw)
            if event:
                yield event

    def _convert(self, raw):
        lib = self._lib
        kind = lib.libinput_event_get_type(raw)
        if kind not in (DEVICE_ADDED, DEVICE_REMOVED) and not SWIPE_BEGIN <= kind <= HOLD_END:
            return None
        device = lib.libinput_event_get_device(raw)
        event = Event(kind, lib.libinput_device_get_sysname(device).decode())
        if kind in (DEVICE_ADDED, DEVICE_REMOVED):
            event.name = lib.libinput_device_get_name(device).decode(errors="replace")
            return event
        gesture = lib.libinput_event_get_gesture_event(raw)
        event.fingers = lib.libinput_event_gesture_get_finger_count(gesture)
        if kind in (SWIPE_UPDATE, PINCH_UPDATE):
            event.dx = lib.libinput_event_gesture_get_dx_unaccelerated(gesture) * MM_PER_UNIT
            event.dy = lib.libinput_event_gesture_get_dy_unaccelerated(gesture) * MM_PER_UNIT
        if kind == PINCH_UPDATE:
            event.scale = lib.libinput_event_gesture_get_scale(gesture)
            event.angle = lib.libinput_event_gesture_get_angle_delta(gesture)
        return event
