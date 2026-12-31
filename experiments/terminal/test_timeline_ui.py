"""End-to-end project editing, musical A/B windows, and both playback clocks."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from studio import Study, draw, width
from pluck import RATE
from production import render_project
from test_resident import Queue

EXAMPLES = Path(__file__).resolve().parents[1]/"nixscore/examples"
SONG = EXAMPLES/"timeline/project.nix"


class TimelineUITests(unittest.TestCase):
    def open(self, path=SONG, **kwargs):
        s = Study(project=path, silent=True, **kwargs)
        self.addCleanup(lambda: s.player.close())
        return s

    def test_pickup_cut_and_partial_bar_navigation(self):
        s = self.open(SONG.with_name("accents.nix"))
        s.execute("seek bar 0")
        self.assertIn("0.4  4/4", "\n".join(draw(s, 112, 30).lines(False)))
        s.execute("seek bar 3")
        self.assertEqual(s.player.at, 5.5)
        s.execute("meter 6/8 3+3 at bar 3 short 1 as brief")
        s.action("\r")
        s.execute("seek bar 4")
        self.assertEqual(s.player.at, 6.5)
        s.action("u")
        s.execute("seek bar 4")
        self.assertEqual(s.player.at, 7)
        s.execute("timeline")
        s.action("down")
        s.action("right")
        row = s.panel.candidate.project.timeline["signatures"][1]
        self.assertEqual(row["q"], dict(num=31, den=12))
        self.assertEqual(row["at"], row["q"])
        s.action("esc")

    def test_preview_commit_undo_redo_and_session(self):
        s = self.open(backend="sdl")
        s.execute("seek bar 3")
        self.assertEqual(s.player.at, 8)
        s.execute("meter 3/4 at bar 2")
        self.assertIn("4.000s → 4.500s", s.panel.output[0])
        for key, right in [("a", 308700), ("b", 330750), ("a", 308700)]:
            s.action(key)
            samples, report = s.player.job.result(timeout=8)
            current = s if key == "a" else s.panel.candidate
            full = render_project(current.result, current.bpm, current.project.mix)
            self.assertEqual(report["window"], (110250, right))
            np.testing.assert_array_equal(samples, full[110250:right])
            self.assertEqual(s.player.at, 5)
            for w, h in [(48,16),(80,24),(112,30)]:
                self.assertTrue(all(width(line) == w for line in draw(s,w,h).lines(False)))
        s.action("esc")
        self.assertEqual(s.player.at, 8)
        self.assertIsNone(s.project.timing)
        self.assertFalse(s.undo)
        s.execute("meter 3/4 at bar 2")
        s.action("\r")
        s.execute("q")
        self.assertFalse(s.quit)
        self.assertEqual(s.bpm.positions[-1], 7)
        s.action("u")
        self.assertEqual(s.bpm.positions[-1], 8)
        self.assertEqual(s.saved, s.edit_state())
        s.action("r")
        s.execute("seek sec 4.5")
        self.assertEqual(s.player.at, 8)
        screen = "\n".join(draw(s,112,30).lines(False))
        self.assertIn("3.2  3/4  60 BPM", screen)
        self.assertIn("3·3/4", screen)
        for key in ("i","up","\r"):
            s.action(key)
        with tempfile.TemporaryDirectory() as root:
            path = s.save(Path(root))
            opened = self.open(session=path)
            self.assertEqual(opened.edit_state(), s.saved)
            self.assertEqual(opened.bpm, s.bpm)
            opened.execute("reload")
            self.assertEqual(opened.bpm, s.bpm)
            self.assertEqual(opened.result, s.result)

    def test_ramp_commands_cursor_cycle_and_repair(self):
        s = self.open(SONG.with_name("curves.nix"))
        def screen():
            return "\n".join(draw(s, 132, 30).lines(False))
        self.assertIn("♩120 fall →q", screen())
        self.assertIn("♩60 rise →s", screen())
        s.execute("seek 6")
        self.assertIn("90 BPM", screen())
        s.execute("seek 9")
        self.assertIn("84.853 BPM", screen())
        s.execute("seek 8")
        self.assertIn("60 BPM", screen())
        s.execute("seek sec 3")
        self.assertAlmostEqual(s.player.at, 4+8*(1-np.exp(-.25)))
        s.execute("tempo 120 at bar 2 ramp seconds as fall")
        self.assertEqual(s.panel.candidate.bpm.ramps[1].axis, "seconds")
        s.action("\r")
        self.assertIn("♩120 fall →s", screen())
        s.execute("seek 6")
        self.assertIn("94.868 BPM", screen())
        s.action("u")
        self.assertEqual(s.bpm.ramps[1].axis, "q")
        s.action("r")
        s.execute("timeline")
        for key in ("down", "down", "c"):
            s.action(key)
        self.assertIsNone(s.panel.candidate.bpm.ramps[1])
        s.action("esc")
        s.execute("tempo 120 at bar 2 ramp step")
        self.assertIsNone(s.panel.candidate.bpm.ramps[1])
        s.action("esc")
        s.execute("tempo drop land")
        self.assertEqual(s.panel.mode, "REPAIR")
        self.assertIn("missing-ramp-end", s.panel.output[0])
        for key in ("right", "\r", "\r"):
            s.action(key)
        self.assertIsNone(s.bpm.ramps[-1])
        self.assertEqual(s.bpm.positions[-1], 8)
        with tempfile.TemporaryDirectory() as root:
            saved = s.save(Path(root))
            opened = self.open(SONG.with_name("curves.nix"), session=saved)
            self.assertEqual(opened.bpm, s.bpm)
        with self.assertRaisesRegex(ValueError, "Expected ramp"):
            s.execute("tempo 120 ramp unsupported")

    def test_ramp_preview_window_matches_each_full_mix(self):
        s = self.open(SONG.with_name("curves.nix"), backend="sdl")
        s.execute("tempo 120 at bar 2 ramp seconds")
        for key in ("a", "b"):
            s.action(key)
            audio, report = s.player.job.result(timeout=8)
            current = s if key == "a" else s.panel.candidate
            full = render_project(current.result, current.bpm, current.project.mix)
            left, right = report["window"]
            self.assertEqual(left, RATE)
            self.assertEqual(right, round(current.bpm.seconds(8)*RATE))
            np.testing.assert_array_equal(audio, full[left:right])
        s.action("esc")

    def test_binding_only_and_invalid_edits(self):
        s = self.open()
        s.execute("tempo 60 at q 8")
        self.assertIn("fixed", s.panel.output[1])
        s.action("\r")
        self.assertTrue(s.project.timing)
        s.execute("meter 3/4 at bar 2")
        self.assertEqual(s.panel.candidate.bpm, s.bpm)
        s.action("\r")
        s.execute("tempo drop start")
        self.assertEqual(s.panel.mode, "CONFLICT")
        self.assertIn("missing-first-tempo", s.panel.output[0])
        s.action("esc")
        s.execute("tempo 90 at bar 3 as slow")
        s.action("\r")
        self.assertEqual(s.bpm.positions[-1], 7)
        s.execute("timeline")
        self.assertIn("90 BPM", " ".join(s.panel.output))

    def test_seeking_both_sides_of_tempo_boundary(self):
        s = self.open(backend="sdl")
        q = Queue()
        with patch("resident.ResidentOutput", return_value=q):
            s.execute("seek 7")
            s.action(" ")
            s.player.job.result(timeout=8)
            s.tick()
            self.assertEqual(s.player.report["startFrame"], 7*RATE//2)
            q.left -= RATE
            s.tick()
            self.assertAlmostEqual(s.player.at, 8.5)
        t = self.open()
        t.execute("seek 9")
        t.action(" ")
        t.player.job.result(timeout=8)
        process = Mock()
        process.poll.return_value = None
        process.stdout.read.return_value = b"POS=00:00:05.125\n"
        with patch("transport.subprocess.Popen", return_value=process) as spawn, patch("transport.os.set_blocking"):
            t.tick()
            self.assertIn("--start=5.000000", spawn.call_args.args[0])
            self.assertAlmostEqual(t.player.at, 9.125)

    def test_legacy_and_regenerated_notes(self):
        s = self.open(EXAMPLES/"sketch.nix")
        s.execute("tempo 90 at bar 2")
        s.action("\r")
        self.assertEqual(s.bpm.positions[-1], 4)
        s.action("u")
        self.assertEqual(s.bpm, 96)
        t = self.open(EXAMPLES/"timeline/groups.nix")
        t.action("right")
        t.execute("edit exact")
        t.action("up")
        t.action("\r")
        t.execute("meter 7/8 3+2+2 at bar 1")
        self.assertEqual(t.panel.mode, "CONFLICT")
        self.assertIn("changed-snapshot", t.panel.output[0])
        self.assertIsNone(t.project.timing)

    def test_choose_again_audition_and_undo_one_repair(self):
        s = self.open(backend="sdl")
        s.execute("tempo 60 at bar 2 beat 4 as slow")
        s.action("\r")
        old = s.edit_state()
        s.execute("meter 3/4 at bar 2")
        self.assertEqual(s.panel.mode,"REPAIR")
        s.action("\r")
        self.assertEqual(s.panel.mode,"REPAIR")
        s.action("right")
        s.action("\r")
        self.assertIn("fixed", s.panel.output[1])
        s.action("esc")
        s.action("right")
        s.action("\r")
        self.assertIn("group", s.panel.output[1])
        for key in ("a", "b"):
            s.action(key)
            samples, report = s.player.job.result(timeout=8)
            version = s if key == "a" else s.panel.candidate
            left, right = report["window"]
            expected = render_project(version.result, version.bpm, version.project.mix)
            np.testing.assert_array_equal(samples, expected[left:right])
        s.action("esc")
        self.assertEqual(s.edit_state(), old)
        s.action("right")
        s.action("\r")
        self.assertIn("next", s.panel.output[1])
        s.action("\r")
        self.assertEqual(s.bpm.positions[-1], 7)
        s.action("u")
        self.assertEqual(s.edit_state(), old)
        s.action("r")
        self.assertEqual(s.project.timeline["speeds"][-1]["position"], {"bar":3})

    def test_roll_marker_click_drag_and_binding(self):
        from terminal_io import mouse_event
        from fractions import Fraction
        s = self.open()

        def drag(name, steps):
            screen = draw(s,112,30)
            x, y = next(k for k,v in screen.hits.items() if v[0]=="marker" and v[1]["id"] == name)
            for kind in ("down","drag","up"):
                mouse_event(s, screen, (kind, x if kind=="down" else x+steps, y))
            return screen.grid[2]

        drag("slow",0)
        self.assertIn("slow", s.panel.output[0])
        s.action("f")
        s.action("\r")
        self.assertEqual(s.project.timeline["speeds"][-1]["position"], 8)
        cols = drag("slow",4)
        moved = 8+Fraction(round(4*s.span*12/cols),12)
        self.assertEqual(s.panel.candidate.bpm.positions[-1], moved)
        s.action("\r")
        drag("slow",0)
        s.action("g")
        s.action("\r")
        self.assertEqual(s.project.timeline["speeds"][-1]["position"]["bar"],3)
        self.assertEqual(s.bpm.positions[-1], moved)
        drag("slow",0)
        s.action("-")
        self.assertIn("59 BPM", s.panel.output[1])
        s.action("esc")
        drag("slow",0)
        s.action("left")
        self.assertEqual(s.panel.candidate.bpm.positions[-1], moved-Fraction(1,12))
        s.action("esc")
        s.execute("meter 3/4 at bar 2 as turn")
        s.action("\r")
        drag("turn", round(3*cols/s.span))
        self.assertEqual(s.panel.candidate.project.timeline["signatures"][-1]["bar"],3)
        s.action("esc")
        self.assertEqual(s.project.timeline["signatures"][-1]["bar"],2)

    def test_session_conflict_startup_and_reload(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"song.nix"
            path.write_text(f"import {SONG}")
            s = self.open(path)
            s.execute("tempo 90 at bar 3 as slow")
            s.action("\r")
            saved = s.save(Path(root))
            path.write_text(f"""args: let p = import {SONG} args; in p // {{
              timeline = p.timeline // {{ tempos = p.timeline.tempos // {{
                slow = {{ position = 8; bpm = 80; }};
              }}; }};
            }}""")
            original = s.project
            s.execute("reload")
            self.assertEqual(s.panel.mode,"REPAIR")
            s.action("esc")
            self.assertIs(s.project, original)
            s.execute("reload")
            for key in ("right","right","\r","\r"):
                s.action(key)
            self.assertFalse(s.undo)
            self.assertEqual(s.project.timing["tempos"]["slow"]["before"]["bpm"],80)
            t = self.open(path,session=saved)
            self.assertEqual(t.panel.mode,"REPAIR")
            for w,h in ((48,16),(80,24),(112,30)):
                self.assertTrue(all(width(row)==w for row in draw(t,w,h).lines(False)))
            for key in ("right","\r","esc","esc"):
                t.action(key)
            self.assertTrue(t.quit)
            u = self.open(path,session=saved)
            for key in ("right","\r","\r"):
                u.action(key)
            self.assertIsNone(u.project.timing)
            self.assertEqual(u.project.timeline["speeds"][-1]["bpm"], 80)
            self.assertIsNone(u.panel.mode)
            u.execute("q")
            self.assertFalse(u.quit)

    def test_seek_group_and_review_shortened_group(self):
        s = self.open(SONG.with_name("groups.nix"))
        s.execute("seek bar 2 beat 2 offset 1/3")
        self.assertAlmostEqual(s.player.at, 29/6)
        with self.assertRaisesRegex(ValueError, "outside beat"):
            s.execute("seek bar 2 beat 2 offset 1")
        s.execute("tempo 90 at bar 2 beat 3 offset 1 as off")
        s.action("\r")
        s.execute("meter 7/8 3+2+2 at bar 2")
        self.assertIn("outside-beat",s.panel.output[0])
        for key in ("right","right","\r","\r"):
            s.action(key)
        self.assertEqual(s.bpm.positions[-1], 6)
        self.assertEqual(s.project.timeline["speeds"][-1]["position"], dict(bar=2,beat=3))
