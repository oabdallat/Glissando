"""Turn finger movement into gesture slots. Pure logic: no devices, no clock, no desktop.

Distances are millimetres on the touchpad. `lookup(slot)` returns the binding for a slot or None,
`fire(slot)` is called each time a gesture triggers.
"""

import math

SWIPE_MM = 10.0       # travel before a swipe counts
PINCH_RATIO = 1.25    # how far fingers must spread or close
ROTATE_DEG = 20.0
DOMINANCE = 1.2       # how much straighter than diagonal a swipe has to be
EVERY_MM = 10.0       # default spacing between repeats
REPEAT_UNITS = 10.0   # for pinch and rotate, one full threshold equals this many "mm" of `every`


class Stepper:
    """Counts travel along one axis: one trigger at the threshold, then one per `every` while it repeats."""

    def __init__(self, forward, backward, threshold, lookup, fire):
        self.slots = {1: forward, -1: backward}
        self.threshold, self.lookup, self.fire = threshold, lookup, fire
        self.direction = 0
        self.anchor = 0.0

    def move(self, position):
        if not self.direction:
            if abs(position) < self.threshold:
                return
            self.direction = 1 if position > 0 else -1
            self.anchor = self.direction * self.threshold
            self._trigger(self.direction)
        first = self.lookup(self.slots[self.direction])
        if not first or not first.get("repeat"):
            return
        # A binding change mid-swipe can shorten `every`, so it is read on each pass.
        while True:
            travel = position - self.anchor
            way = 1 if travel > 0 else -1
            binding = self.lookup(self.slots[way])
            every = (binding or first).get("every", EVERY_MM)
            if abs(travel) < every:
                return
            self.anchor += way * every
            if binding and binding.get("repeat"):
                self._trigger(way)

    def _trigger(self, way):
        if self.lookup(self.slots[way]):
            self.fire(self.slots[way])


class GestureRecognizer:
    """Swipes, pinches, rotations and holds, from libinput gesture events."""

    def __init__(self, lookup, fire, settings, schedule):
        """`settings()` returns the live config. `schedule(ms, callback)` returns a cancel function."""
        self.lookup, self.fire, self.settings, self.schedule = lookup, fire, settings, schedule
        self._cancel_hold = None
        self._reset()

    def _reset(self):
        self.fingers = 0
        self.x = self.y = self.angle = 0.0
        self.stepper = None

    def stop(self):
        if self._cancel_hold:
            self._cancel_hold()
            self._cancel_hold = None
        self._reset()

    def hold_begin(self, fingers):
        self.stop()
        slot = f"hold:{fingers}"
        if self.lookup(slot):
            self._cancel_hold = self.schedule(self.settings()["hold_ms"], lambda: self._held(slot))

    def _held(self, slot):
        self._cancel_hold = None
        if self.lookup(slot):
            self.fire(slot)

    def begin(self, fingers):
        self.stop()
        self.fingers = fingers

    def swipe(self, dx, dy):
        if not self.fingers:
            return
        self.x += dx
        self.y += dy
        if not self.stepper:
            threshold = SWIPE_MM / self.settings()["sensitivity"]
            ax, ay = abs(self.x), abs(self.y)
            if max(ax, ay) < threshold or max(ax, ay) < min(ax, ay) * DOMINANCE:
                return
            self.horizontal = ax > ay
            ways = ("right", "left") if self.horizontal else ("down", "up")
            self.stepper = Stepper(*(f"swipe:{self.fingers}:{w}" for w in ways), threshold, self.lookup, self.fire)
        self.stepper.move(self.x if self.horizontal else self.y)

    def pinch(self, scale, angle_delta):
        """`scale` is relative to the start of the gesture."""
        if not self.fingers or scale <= 0:
            return
        self.angle += angle_delta
        sensitivity = self.settings()["sensitivity"]
        spread = math.log(scale) / math.log(PINCH_RATIO) * REPEAT_UNITS * sensitivity
        turn = self.angle / ROTATE_DEG * REPEAT_UNITS * sensitivity
        if not self.stepper:
            # Both always change a little together. Only what the user has set up competes.
            pinch = (f"pinch:{self.fingers}:out", f"pinch:{self.fingers}:in")
            rotate = (f"rotate:{self.fingers}:right", f"rotate:{self.fingers}:left")
            candidates = [
                (abs(value), pair) for value, pair in ((spread, pinch), (turn, rotate))
                if abs(value) >= REPEAT_UNITS and any(map(self.lookup, pair))
            ]
            if not candidates:
                return
            pair = max(candidates)[1]
            self.turning = pair is rotate
            self.stepper = Stepper(*pair, REPEAT_UNITS, self.lookup, self.fire)
        self.stepper.move(turn if self.turning else spread)

    def end(self):
        self.stop()


class ContactRecognizer:
    """Edge slides and four or five finger taps, which libinput does not report. Works on raw contacts.

    Each frame is (time in seconds, {id: (x, y)}) with positions in mm from the top left corner.
    """

    TAP_SECONDS = 0.28
    TAP_MM = 4.0
    EDGE_MM = 8.0  # travel before an edge slide counts

    def __init__(self, width, height, lookup, fire, settings):
        self.width, self.height = width, height
        self.lookup, self.fire, self.settings = lookup, fire, settings
        self._reset()

    def _reset(self):
        self.began = None
        self.starts = {}
        self.most = 0
        self.still = True
        self.edge = None
        self.stepper = None

    def cancel(self):
        """A physical click: this touch is no longer a tap or a slide."""
        if self.began is None:
            return  # a separate button, pressed without a finger on the pad
        self.still = False
        self.edge = "no"

    def start_edge(self, x, y):
        """The edge a finger started on, or "no". At the standard width these are exactly the zones where
        libinput ignores a lone finger (8 % of the sides, 8 mm at most, and 5 % at the top), so the
        pointer stays put during a slide."""
        scale = self.settings()["edge_mm"] / 8
        side = scale * min(8.0, self.width * 0.08)
        if x <= side or x >= self.width - side:
            return "left" if x <= side else "right"
        return "top" if y <= scale * self.height * 0.05 else "no"

    def frame(self, now, contacts):
        if not contacts:
            if self.began is not None:
                slot = f"tap:{self.most}"
                if self.still and now - self.began <= self.TAP_SECONDS and self.lookup(slot):
                    self.fire(slot)
                self._reset()
            return
        if self.began is None:
            self.began = now
        for key, (x, y) in contacts.items():
            sx, sy = self.starts.setdefault(key, (x, y))
            if math.hypot(x - sx, y - sy) > self.TAP_MM:
                self.still = False
        self.most = max(self.most, len(contacts))
        if self.most == 1 and len(self.starts) == 1:
            self._slide(*next(iter(contacts.items())))
        else:
            self.edge = "no"

    def _slide(self, key, position):
        sx, sy = self.starts[key]
        if self.edge is None:
            self.edge = self.start_edge(sx, sy)
            ways = ("right", "left") if self.edge == "top" else ("down", "up")
            slots = [f"edge:{self.edge}:{w}" for w in ways]
            if self.edge != "no" and not any(map(self.lookup, slots)):
                self.edge = "no"
            self.stepper = Stepper(*slots, self.EDGE_MM, self.lookup, self.fire)
        if self.edge == "no":
            return
        dx, dy = position[0] - sx, position[1] - sy
        along, across = (dx, dy) if self.edge == "top" else (dy, dx)
        if not self.stepper.direction and abs(across) > max(abs(along), 3.0):
            self.edge = "no"  # heading into the pad: ordinary pointer movement
            return
        self.stepper.move(along)
