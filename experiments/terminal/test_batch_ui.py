"""Fixed group preview, audition, undo and review in the ordinary terminal."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from studio import Study, address, beat, draw, width

EXAMPLES = Path(__file__).resolve().parents[1] / "nixscore/examples"
FOLD = EXAMPLES / "fold.nix"


class BatchUITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def open(self, project=FOLD, session=None):
        s = Study(project=project, session=session, silent=True)
        self.addCleanup(s.player.close)
        return s

    def command(self, s, text):
        for key in ":" + text + "\r":
            s.action(key)

    def test_preview_cancel_audition_and_undo(self):
        s = self.open()
        s.player.at = 1.25
        self.command(s, "batch invert up chord")
        self.assertEqual(s.panel.mode, "PREVIEW", s.message)
        self.assertEqual(len(s.panel.output), 3)
        self.assertFalse(s.layer or s.undo)
        for w, h in ((48, 16), (90, 32)):
            rows = list(draw(s, w, h).lines(False))
            self.assertTrue(all(width(row) == w for row in rows))
            self.assertIn("fixed", "".join(rows))
        samples = []
        for key in ("a", "b"):
            s.action(key)
            path, report = s.player.job.result(timeout=10)
            samples.append(sf.read(path)[0])
            self.assertEqual(report["window"], s.panel.window)
        self.assertGreater(np.abs(samples[0] - samples[1]).max(), .01)
        s.action("esc")
        self.assertEqual(s.player.at, 1.25)
        self.assertFalse(s.layer or s.undo or s.panel.mode)
        self.command(s, "batch invert up chord")
        s.action("\r")
        self.assertEqual(len(s.undo), 1)
        self.assertTrue(s.result["batch"]["applied"])
        committed = s.result
        s.action("u")
        self.assertFalse(s.layer)
        s.action("r")
        self.assertEqual(s.result, committed)
        path = s.save(self.tmp)
        restored = self.open(session=path)
        self.assertEqual(restored.result, committed)
        restored.action("i")
        self.assertIsNone(restored.draft)
        self.command(restored, "unbatch")
        self.assertFalse(restored.layer)
        restored.action("u")
        self.assertEqual(restored.result, committed)

    def test_range_and_marks_are_separate_and_atomic(self):
        s = self.open()
        s.action("m")
        target = address(s.current["ref"])
        self.command(s, "batch shift -1/3 range 0 1")
        self.assertIn("outside", s.message)
        self.assertFalse(s.undo or s.layer or s.panel.mode)
        self.command(s, "batch shift 1/3 range 0 1")
        self.assertEqual(len(s.panel.output), 4)
        s.action("\r")
        self.assertEqual(str(beat(s.note["at"])), "1/3")
        s.action("u")
        self.assertEqual(s.marks, {target})
        self.command(s, "batch transpose -2")
        self.assertEqual(len(s.panel.output), 1)
        s.action("\r")
        self.assertEqual(s.result["batch"]["query"], {"targets": [target]})
        self.assertEqual(beat(s.note["at"]), 0)

    def test_reload_conflict_and_explicit_removal(self):
        path = self.tmp / "song.nix"
        path.write_text(FOLD.read_text())
        s = self.open(path)
        self.command(s, "batch transpose 2 family")
        s.action("\r")
        self.assertEqual(len(s.result["batch"]["members"]), 2)
        saved = s.save(self.tmp)
        path.write_text(FOLD.read_text().replace("middle ? lib.pitches.Fs4", "middle ? 67"))
        self.command(s, "reload")
        self.assertFalse(s.undo)
        for view in [s, self.open(path, saved)]:
            self.assertFalse(view.result["batch"]["applied"])
            self.assertIn("Blocked", self.status(view))
            view.action(" ")
            self.assertFalse(view.player.active)
            self.command(view, "batch")
            self.assertEqual(view.panel.mode, "BATCH")
            self.assertIn("changed", " ".join(view.panel.output))
            view.action("esc")
            self.command(view, "unbatch")
            self.assertFalse(view.result["issues"])
            self.assertEqual(view.note["pitch"], 67)

    def status(self, s):
        s.message = ""
        return "".join(draw(s, 100, 30).lines(False))
