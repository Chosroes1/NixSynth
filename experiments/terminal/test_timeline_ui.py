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
