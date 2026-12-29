"""Single-note timing edits on a real review layer."""
from fractions import Fraction as Q
from pathlib import Path
import tempfile
import unittest

from studio import Study, beat, draw, width
from terminal_io import mouse_event

PAIR = Path(__file__).resolve().parents[1] / "nixscore/examples/onset/pair.nix"


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.s = Study(project=PAIR, silent=True)
        self.addCleanup(self.s.player.close)
        self.keys("right", "i")
        self.assertEqual(self.s.current["ref"]["event"], "y")

    def keys(self, *keys):
        for key in keys:
            self.s.action(key)

    def timing(self):
        note = self.s.note
        at, gate = beat(note["at"]), beat(note["duration"])
        return at, gate, at + gate

    def test_round_trip_and_explicit_snapshot(self):
        s = self.s
        self.keys("right")
        moved = s.snapshot()
        self.keys("k")
        self.assertEqual(s.snapshot(), moved)
        self.keys("left")
        self.assertEqual(self.timing(), (Q(1,2), Q(11,24), Q(23,24)))
        self.assertNotIn("shift", s.current["edit"])
        for w, h in ((48,16), (80,24), (112,32)):
            lines = list(draw(s,w,h).lines(False))
            self.assertTrue(all(width(line) == w for line in lines))
            for fragment in ("KEEP OFF", "11/24", "23/24", "F fix gate"):
                self.assertIn(fragment, "".join(lines))
        self.keys("k", "\r")
        self.assertIsNotNone(s.draft)
        self.assertFalse(s.undo)
        self.assertIn("fixed gate", s.message)
        with self.assertRaisesRegex(ValueError, "draft"):
            s.save()
        self.keys("F")
        self.assertIsNone(s.draft)
        self.assertEqual(len(s.undo), 1)
        self.keys("u")
        self.assertFalse(s.layer)
        self.keys("r")
        with tempfile.TemporaryDirectory() as tmp:
            path = s.save(Path(tmp))
            restored = Study(project=PAIR, session=path, silent=True)
            self.addCleanup(restored.player.close)
            self.assertEqual(restored.note, s.note)
        self.keys("i", "G", "\r")
        self.assertFalse(s.layer)
        self.assertEqual(self.timing()[2], Q(7,8))

    def test_drag_is_one_move_and_can_change_pitch(self):
        s = self.s
        self.keys("right", "k", "right")
        expected = self.timing()
        self.assertEqual(expected, (Q(2,3), Q(7,24), Q(23,24)))
        self.keys("esc", "i", "right", "k")
        before = s.snapshot()
        c = draw(s, 112, 30)
        x,y = next(p for p, hit in c.hits.items() if hit == ("event", s.index))
        step = round(c.grid[2] / 12)
        mouse_event(s, c, ("down", x, y))
        for offset in (step, -step, 4*step):
            mouse_event(s, c, ("drag", x+offset, y))
            self.assertEqual(s.snapshot(), before)
        mouse_event(s, c, ("up", x+step, y-1))
        self.assertEqual(self.timing(), expected)
        self.assertEqual(s.note["pitch"], 77)
        self.keys("esc")
        self.assertFalse(s.undo or s.layer or s.keep_off or s.needs_freeze)

    def test_gate_order_and_invalid_input(self):
        s = self.s
        self.keys(*"g1/4\r", "k", "right")
        self.assertEqual(self.timing()[2], Q(3,4))
        self.keys("esc", "i", "k", "right", *"g1/4\r")
        self.assertEqual(self.timing()[2], Q(5,6))
        before = s.snapshot()
        for value in ("0", "1/0", "/", "-1/4", "0.5"):
            self.keys("g", *value, "\r")
            self.assertTrue(s.message)
            self.assertEqual(s.snapshot(), before)
            self.keys("esc")
            self.assertIsNotNone(s.draft)
        self.keys(("move", (3, 3)))
        self.assertIn("invalid-duration", s.message)
        self.assertEqual(s.snapshot(), before)
        self.keys(("move", (5, 1)))
        self.assertIn("Outside", s.message)
        self.assertEqual(s.snapshot(), before)

    def test_fixed_same_value_and_reset_leave_other_changes(self):
        s = self.s
        self.keys("up", *"g3/8\r", "\r")
        self.assertEqual(s.current["edit"]["set"]["duration"], dict(num=3, den=8))
        self.keys("i", "k", "right", "G", "\r")
        self.assertEqual(set(s.current["edit"]["set"]), {"params"})
        self.assertEqual(self.timing(), (Q(7,12), Q(3,8), Q(23,24)))

    def test_keep_steps_review_append_and_freeze(self):
        s = self.s
        self.keys("right", "k", "left", "S")
        self.assertIsNone(s.draft)
        self.assertEqual(len(s.current["edit"]["gestures"]), 2)
        self.assertNotIn("set", s.current["edit"])
        original = s.snapshot()
        self.keys(*":gestures\r")
        self.assertIn("lock=-1/12", " ".join(s.panel.output))
        self.assertIn("off 23/24", " ".join(s.panel.output))
        self.keys("esc", "i", "up", "right", "\r")
        self.assertEqual(len(s.current["edit"]["gestures"]), 3)
        self.keys("u")
        self.assertEqual(s.snapshot(), original)
        with tempfile.TemporaryDirectory() as tmp:
            file = s.save(Path(tmp))
            longer = Path(tmp)/"longer.nix"
            longer.write_text(f'(import {PAIR.with_name("reopen.nix")}).longer')
            opened = Study(project=longer, session=file, silent=True)
            self.addCleanup(opened.player.close)
            self.assertEqual(beat(opened.note["duration"]), Q(7,12))
            opened.execute("reload")
            self.assertEqual(beat(opened.note["duration"]), Q(7,12))
        self.keys("i", "F")
        self.assertNotIn("gestures", s.current["edit"])
        self.assertEqual(self.timing()[2], Q(23,24))
        self.keys("u")
        self.assertEqual(s.snapshot(), original)

    def test_reopen_invalid_step_stops_playback(self):
        self.keys("k", "right", *"g1/4\r", "S")
        with tempfile.TemporaryDirectory() as tmp:
            path = self.s.save(Path(tmp))
            short = Path(tmp)/"short.nix"
            short.write_text(f'(import {PAIR.with_name("reopen.nix")}).phrase '
                             '{ gate = { num = 1; den = 12; }; }')
            blocked = Study(project=short, session=path, silent=True)
            self.addCleanup(blocked.player.close)
            self.assertIn("step 1", "".join(draw(blocked,80,24).lines(False)))
            blocked.action(" ")
            self.assertFalse(blocked.player.active)
            self.assertTrue(blocked.result["issues"])
            blocked.execute("review 1")
            blocked.execute("gestures")
            self.assertIn("invalid-duration", " ".join(blocked.panel.output))
            blocked.action("esc")
            blocked.execute("dropstep 1 1")
            self.assertFalse(blocked.result["issues"])
            self.assertEqual(blocked.layer[0]["edit"]["gestures"][0]["name"], "setGate")
            blocked.action("u")
            self.assertEqual(blocked.result["issues"][0]["id"], "1")
