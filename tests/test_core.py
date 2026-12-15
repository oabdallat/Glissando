import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from glissando import actions, cli, config, evdev, fusuma, keys, service
from glissando.recognizer import ContactRecognizer, GestureRecognizer
from glissando.slots import SLOTS, conflict


class Rig:
    """A recogniser with given bindings that remembers what fired."""

    def __init__(self, bindings, **settings):
        self.fired, self.timers, self.bindings = [], [], bindings
        self.settings = {**config.default(), **settings}

    def lookup(self, slot):
        return self.bindings.get(slot)

    def schedule(self, ms, callback):
        timer = [ms, callback]
        self.timers.append(timer)
        return lambda: self.timers.remove(timer) if timer in self.timers else None

    def gestures(self):
        return GestureRecognizer(self.lookup, self.fired.append, lambda: self.settings, self.schedule)

    def contacts(self):
        return ContactRecognizer(120, 75, self.lookup, self.fired.append, lambda: self.settings)


ONCE = {"type": "mute"}
REPEAT = {"type": "volume-up", "step": 2, "repeat": True, "every": 5}


class Gestures(unittest.TestCase):
    def swipe(self, rig, steps, fingers=3):
        g = rig.gestures()
        g.begin(fingers)
        for step in steps:
            g.swipe(*step)
        g.end()
        return rig.fired

    def test_each_direction(self):
        for way, step in {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}.items():
            rig = Rig({s: ONCE for s in SLOTS})
            self.assertEqual(self.swipe(rig, [step] * 40, 4), [f"swipe:4:{way}"])

    def test_small_and_diagonal_movement_is_ignored(self):
        rig = Rig({s: ONCE for s in SLOTS})
        self.assertEqual(self.swipe(rig, [(0, -1)] * 9), [])
        self.assertEqual(self.swipe(rig, [(1, 1)] * 40), [])

    def test_repeats_by_distance_and_follows_a_reversal(self):
        rig = Rig({"swipe:3:up": REPEAT, "swipe:3:down": {**REPEAT, "type": "volume-down"}})
        fired = self.swipe(rig, [(0, -1)] * 20 + [(0, 1)] * 10)
        self.assertEqual(fired, ["swipe:3:up"] * 3 + ["swipe:3:down"] * 2)

    def test_single_action_does_not_fire_the_opposite_on_the_way_back(self):
        rig = Rig({"swipe:3:left": ONCE, "swipe:3:right": ONCE})
        self.assertEqual(self.swipe(rig, [(-1, 0)] * 20 + [(1, 0)] * 60), ["swipe:3:left"])

    def test_one_big_jump_fires_every_step(self):
        self.assertEqual(len(self.swipe(Rig({"swipe:3:up": REPEAT}), [(0, -30)])), 5)

    def test_sensitivity_shortens_the_swipe(self):
        self.assertEqual(self.swipe(Rig({"swipe:3:up": ONCE}, sensitivity=2.0), [(0, -1)] * 6), ["swipe:3:up"])

    def test_pinch_and_rotate_do_not_get_in_each_others_way(self):
        both = {s: ONCE for s in SLOTS}
        for scale, angle, slot in ((0.97, 0.2, "pinch:4:in"), (1.03, 0, "pinch:4:out"),
                                   (0.999, 2, "rotate:4:right"), (1.001, -2, "rotate:4:left")):
            rig = Rig(both)
            g = rig.gestures()
            g.begin(4)
            for i in range(1, 25):
                g.pinch(scale ** i, angle)
            self.assertEqual(rig.fired, [slot])

    def test_rotation_without_a_binding_leaves_the_pinch_alone(self):
        rig = Rig({"pinch:4:in": ONCE})
        g = rig.gestures()
        g.begin(4)
        for i in range(1, 30):
            g.pinch(0.98 ** i, 3)
        self.assertEqual(rig.fired, ["pinch:4:in"])

    def test_hold_fires_after_the_delay_and_not_when_fingers_move(self):
        rig = Rig({"hold:3": ONCE}, hold_ms=600)
        g = rig.gestures()
        g.hold_begin(3)
        self.assertEqual(rig.timers[0][0], 600)
        g.begin(3)  # turned into a swipe
        self.assertEqual(rig.timers, [])
        g.hold_begin(3)
        rig.timers[0][1]()
        self.assertEqual(rig.fired, ["hold:3"])


class Contacts(unittest.TestCase):
    def tap(self, fingers, seconds=0.1, moved=0):
        rig = Rig({s: ONCE for s in SLOTS})
        c = rig.contacts()
        c.frame(0, {i: (30 + 10 * i, 30) for i in range(fingers - 1)})
        c.frame(0.02, {i: (30 + 10 * i, 30 + moved) for i in range(fingers)})
        c.frame(seconds, {0: (30, 30 + moved)})
        c.frame(seconds, {})
        return rig.fired

    def test_taps(self):
        self.assertEqual(self.tap(4), ["tap:4"])
        self.assertEqual(self.tap(5), ["tap:5"])
        self.assertEqual(self.tap(3), [])
        self.assertEqual(self.tap(4, seconds=0.5), [])
        self.assertEqual(self.tap(4, moved=8), [])

    def slide(self, points, bindings=None, **settings):
        rig = Rig({"edge:left:up": REPEAT, "edge:right:down": REPEAT} if bindings is None else bindings, **settings)
        c = rig.contacts()
        for i, p in enumerate(points):
            c.frame(i / 100, {7: p})
        c.frame(1, {})
        return rig.fired

    def test_edge_slides(self):
        self.assertEqual(self.slide([(3, 60 - i) for i in range(20)]), ["edge:left:up"] * 3)
        self.assertEqual(self.slide([(118, 20 + i) for i in range(20)]), ["edge:right:down"] * 3)
        self.assertEqual(self.slide([(30 + i, 3) for i in range(20)], {"edge:top:right": ONCE}), ["edge:top:right"])

    def test_ordinary_pointer_movement_is_not_a_slide(self):
        self.assertEqual(self.slide([(40, 60 - i) for i in range(40)]), [])
        self.assertEqual(self.slide([(3 + i, 60 - i * 0.5) for i in range(40)]), [])
        self.assertEqual(self.slide([(3, 60 - i) for i in range(40)], {}), [])

    def test_a_second_finger_or_a_click_ends_the_slide(self):
        for interrupt in (lambda c: c.frame(0.01, {1: (3, 58), 2: (60, 30)}), lambda c: c.cancel()):
            rig = Rig({"edge:left:up": REPEAT})
            c = rig.contacts()
            c.frame(0, {1: (3, 60)})
            interrupt(c)
            for i in range(30):
                c.frame(0.02 + i / 100, {1: (3, 58 - i)})
            self.assertEqual(rig.fired, [])


    def test_a_button_pressed_without_a_finger_spoils_nothing(self):
        rig = Rig({"tap:4": ONCE})
        c = rig.contacts()
        c.frame(0, {})
        c.cancel()
        c.frame(1, {i: (30 + 10 * i, 30) for i in range(4)})
        c.frame(1.1, {})
        self.assertEqual(rig.fired, ["tap:4"])


class Reader(unittest.TestCase):
    def read(self, *events):
        """What the reader makes of these (kind, code, value) events."""
        r = evdev.ContactReader.__new__(evdev.ContactReader)
        r.fd, out = os.pipe2(os.O_NONBLOCK)
        self.addCleanup(r.close)
        self.addCleanup(os.close, out)
        r.path, r.slots, r.slot, r.x0, r.y0, r.rx, r.ry = "", 1, 0, 0, 0, 1, 1
        r._dropped = r._clicked = False
        r.state = [{evdev.MT_ID: -1, evdev.MT_X: 0, evdev.MT_Y: 0, evdev.MT_TOOL: 0}]
        for event in events:
            os.write(out, evdev._EVENT.pack(0, 0, *event))
        return r.read()

    def test_a_palm_stays_a_palm(self):
        sync, down, up = (0, 0, 0), (3, evdev.MT_ID, 1), (3, evdev.MT_ID, -1)
        palm, finger = (3, evdev.MT_TOOL, evdev.TOOL_PALM), (3, evdev.MT_TOOL, 0)
        # The kernel leaves out values that did not change, so the second palm comes without its tool type.
        frames = self.read(down, palm, sync, up, sync, (3, evdev.MT_ID, 2), sync, up, sync, (3, evdev.MT_ID, 3), finger, sync)
        self.assertEqual([len(f[2]) for f in frames], [0, 0, 0, 0, 1])

    def test_a_click_comes_after_the_finger_that_made_it(self):
        items = self.read((1, evdev.BTN_LEFT, 1), (3, evdev.MT_ID, 1), (0, 0, 0))
        self.assertEqual([i[0] for i in items], ["frame", "click"])


class Config(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "a" / "config.json"

    def test_round_trip_and_defaults(self):
        self.assertEqual(config.load(self.path), config.default())
        data = config.default()
        data["profiles"].append({"name": "Firefox", "apps": ["org.mozilla.firefox"], "bindings": {"tap:4": {"type": "none"}}})
        config.save(data, self.path)
        self.assertEqual(config.load(self.path), data)
        self.assertEqual(os.listdir(self.path.parent), ["config.json"])

    def test_presets_are_valid(self):
        for preset in config.PRESETS.values():
            for slot, binding in preset["bindings"].items():
                config.check_binding(slot, binding)

    def test_saving_keeps_a_symlink(self):
        real = Path(self.dir.name) / "dotfiles.json"
        self.path.parent.mkdir()
        self.path.symlink_to(real)
        config.save(config.default(), self.path)
        self.assertTrue(self.path.is_symlink() and real.exists())

    def test_bad_settings_are_refused_and_never_saved(self):
        def broken(**changes):
            return {**config.default(), **changes}

        base = {"name": "Everywhere", "apps": []}
        cases = [
            [], {}, broken(version=2), broken(sensitivity="fast"), broken(sensitivity=True), broken(hold_ms=-1),
            broken(sensitivity=float("nan")), broken(enabled="yes"), broken(profiles=[]),
            broken(profiles=[{**base, "bindings": {"swipe:9:up": {"type": "mute"}}}]),
            broken(profiles=[{**base, "bindings": {"tap:4": {"type": "format-disk"}}}]),
            broken(profiles=[{**base, "bindings": {"tap:4": {"type": []}}}]),
            broken(profiles=[{**base, "bindings": {"tap:4": {"type": "app", "app": "a", "label": 5}}}]),
            broken(profiles=[{**base, "bindings": {"tap:4": {"type": "volume-up", "step": 500}}}]),
            broken(profiles=[{**base, "bindings": {"tap:4": {"type": "keys", "keys": "Ctrl+Nope"}}}]),
            broken(profiles=[{**base, "bindings": {"tap:4": {"type": "command", "command": " "}}}]),
            broken(profiles=[{**base, "bindings": {}}, {"name": "No app", "apps": [], "bindings": {}}]),
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(config.ConfigError):
                config.save(case, self.path)
        self.assertFalse(self.path.exists())
        self.path.parent.mkdir(exist_ok=True)
        for text in ("{oops", "\udcff"):
            self.path.write_text(text, "utf-8", "surrogateescape")
            with self.assertRaises(config.ConfigError):
                config.load(self.path)

    def test_app_profiles(self):
        data = config.default()
        everywhere, data["profiles"][0]["bindings"] = {"tap:4": ONCE, "tap:5": ONCE}, {"tap:4": ONCE, "tap:5": ONCE}
        data["profiles"].append({"name": "B", "apps": ["Firefox"], "bindings": {"tap:4": {"type": "none"}, "hold:3": REPEAT}})
        find = config.find_binding
        self.assertEqual(find(data, "tap:4"), everywhere["tap:4"])
        self.assertIsNone(find(data, "tap:4", "firefox"))
        self.assertEqual(find(data, "tap:5", "firefox"), ONCE)
        self.assertEqual(find(data, "hold:3", "firefox"), REPEAT)
        self.assertIsNone(find(data, "hold:3", "konsole"))


    def test_changes_are_noticed_through_a_link(self):
        from gi.repository import GLib

        folder = Path(self.dir.name)
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(folder / "cfg")):
            seen = []
            watch = config.Watch(lambda: seen.append(1))

            def saw(act):
                seen.clear()
                act()
                deadline = time.time() + 3
                while not seen and time.time() < deadline:
                    GLib.MainContext.default().iteration(False)
                    time.sleep(0.005)
                return bool(seen)

            self.assertTrue(saw(lambda: config.save(config.default())))
            (folder / "dots").mkdir()

            def link():
                config.config_path().replace(folder / "dots/g.json")
                config.config_path().symlink_to(folder / "dots/g.json")

            self.assertTrue(saw(link))  # linked while we were running
            self.assertEqual(len(watch.monitors), 2)
            while GLib.MainContext.default().iteration(False):
                pass
            self.assertTrue(saw(lambda: config.save(config.default())))
            self.assertTrue(config.config_path().is_symlink())


class Keys(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(keys.parse("Ctrl+Shift+Tab"), [0xFFE3, 0xFFE1, 0xFF09])
        self.assertEqual(keys.parse(" meta + e "), [0xFFEB, ord("e")])
        self.assertEqual(keys.parse("Ctrl++"), [0xFFE3, 0x2B])
        self.assertEqual(keys.parse("F12"), [0xFFC9])
        self.assertEqual(keys.parse("€"), [0x010020AC])
        for bad in ("", "Ctrl+", "a+b", "Ctrl+Ctrl", "Hyper+x", "Ctrl+Foo"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                keys.parse(bad)


class Volume(unittest.TestCase):
    def apply(self, level, delta):
        calls = []

        def run(argv, **_):
            calls.append(argv[1:])
            return mock.Mock(stdout=f"Volume: {level}\n")

        with mock.patch.object(actions.subprocess, "run", run):
            return actions.Volume._apply(delta), calls

    def test_limits(self):
        self.assertEqual(self.apply("0.50", 5)[0], 55)
        self.assertEqual(self.apply("0.99", 5)[0], 100)
        self.assertEqual(self.apply("0.02", -5)[0], 0)
        self.assertEqual(self.apply("1.30", 5)[0], 130)  # boosted on purpose: no sudden drop

    def test_turning_up_unmutes(self):
        self.assertIn(["set-mute", "@DEFAULT_AUDIO_SINK@", "0"], self.apply("0.50 [MUTED]", 5)[1])
        self.assertEqual(len(self.apply("0.50 [MUTED]", -5)[1]), 2)


class Fusuma(unittest.TestCase):
    def test_convert(self):
        bindings, skipped = fusuma.convert({
            "swipe": {3: {
                "up": {"update": {"command": "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+", "interval": 0.5}},
                "down": {"command": "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"}, "left": {"command": "echo hi"}, "right": {}}},
            "rotate": {2: {"clockwise": {"command": "x"}}}, "hold": {4: {"command": "y"}, 1: {"command": "z"}},
            "pinch": {"in": {"command": "q"}}, "threshold": {"swipe": 1}})
        self.assertEqual(bindings["swipe:3:up"], {"type": "volume-up", "step": 2, "repeat": True, "every": 3})
        self.assertEqual(bindings["swipe:3:down"], {"type": "volume-down", "step": 5})
        self.assertEqual(bindings["swipe:3:left"], {"type": "command", "command": "echo hi"})
        self.assertEqual(set(bindings), {"swipe:3:up", "swipe:3:down", "swipe:3:left", "rotate:2:right", "hold:4"})
        self.assertEqual(len(skipped), 3)
        for slot, binding in bindings.items():
            config.check_binding(slot, binding)
        self.assertEqual(fusuma.convert(None), ({}, []))


    def test_only_fusuma_itself_is_stopped(self):
        for argv, expected in (([b"/usr/bin/ruby-mri", b"/home/a/bin/fusuma", b""], True), ([b"fusuma", b"-d"], True),
                               ([b"vim", b"fusuma"], False), ([b"ruby", b"other.rb"], False), ([b""], False)):
            self.assertIs(fusuma.is_fusuma(argv), expected, argv)

    def test_turn_off_keeps_the_autostart_entry(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, XDG_CONFIG_HOME=home), \
                mock.patch.object(fusuma.subprocess, "run"), mock.patch.object(fusuma, "processes", return_value=[]):
            entry = fusuma.autostart_file()
            entry.parent.mkdir()
            entry.write_text("[Desktop Entry]\nExec=/x/fusuma\n")
            fusuma.turn_off()
            fusuma.turn_off()
            self.assertEqual(entry.read_text(), "[Desktop Entry]\nHidden=true\nExec=/x/fusuma\n")


    def test_fusuma_stays_on_when_the_service_cannot_start(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, XDG_CONFIG_HOME=home), \
                mock.patch.object(fusuma, "read", return_value=({"swipe:3:left": {"type": "lock"}}, [])), \
                mock.patch.object(fusuma, "turn_off") as off, \
                mock.patch.object(service.subprocess, "run", return_value=mock.Mock(returncode=1, stderr="", stdout="")), \
                mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(cli.main(["import-fusuma"]), 1)
            off.assert_not_called()
            self.assertFalse(config.config_path().exists())
            self.assertIn("not installed", err.getvalue())

    def test_nothing_is_switched_off_unasked(self):
        for found in (({}, []), ({"tap:4": ONCE}, ["swipe:3:left"])):
            with mock.patch.object(fusuma, "read", return_value=found), mock.patch.object(fusuma, "turn_off") as off, \
                    mock.patch.object(config, "save") as save, mock.patch("sys.stdin", io.StringIO()), mock.patch("builtins.print"):
                self.assertEqual(cli._import_fusuma(), 1)
            off.assert_not_called()
            save.assert_not_called()


class Service(unittest.TestCase):
    @unittest.skipUnless(shutil.which("systemd-analyze") and Path("/usr/lib/systemd/user/plasma-workspace.target").exists(), "needs Plasma's units")
    def test_the_login_order_has_no_cycle(self):
        with tempfile.TemporaryDirectory() as folder:
            text = (Path(__file__).parents[1] / "packaging/glissando.service").read_text()
            unit = Path(folder) / "glissando.service"
            unit.write_text(text.replace("@BINDIR@/glissando", "/usr/bin/true"))
            wants = Path(folder) / "plasma-workspace.target.wants"
            wants.mkdir()
            (wants / unit.name).symlink_to(unit)
            result = subprocess.run(["systemd-analyze", "--user", "verify", "plasma-workspace.target"], capture_output=True, text=True,
                                    check=False, env={**os.environ, "SYSTEMD_UNIT_PATH": folder + ":"})
        self.assertNotIn("glissando", result.stderr)


class Catalogue(unittest.TestCase):
    def test_conflicts_depend_on_the_desktop_layout(self):
        self.assertFalse(conflict("swipe:3:left", 1, 1))
        self.assertTrue(conflict("swipe:3:left", 2, 1))
        self.assertFalse(conflict("swipe:3:left", 2, 2))  # one column: nothing to the left or right
        self.assertTrue(conflict("swipe:3:up", 2, 2))
        self.assertTrue(conflict("swipe:4:up", 1, 1))
        self.assertFalse(conflict("tap:4", 4, 2))

    def test_describe(self):
        for kind, action in actions.ACTIONS.items():
            binding = {"type": kind, **{f: 5 if f == "step" else "thing" for f in action.fields}}
            self.assertTrue(actions.describe(binding))
        self.assertEqual(actions.describe({"type": "volume-up", "step": 2}), "Volume up 2%")
        json.dumps(config.default())


if __name__ == "__main__":
    unittest.main()
