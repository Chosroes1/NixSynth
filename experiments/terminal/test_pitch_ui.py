"""Microtonal roll, real preview files, drafts and binding conflicts."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from studio import Study, draw, width
from terminal_io import mouse_event
from tuning import frequency

TUNING = Path(__file__).resolve().parents[1] / "nixscore/examples/tuning"


class PitchUITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.s = self.open(TUNING / "motion.nix")

    def open(self, project, session=None):
        study = Study(project=project, session=session, silent=True)
        self.addCleanup(study.player.close)
        return study

    def keys(self, *keys):
        for key in keys:
            self.s.action(key)

    def test_roll_drag_and_hz_lock(self):
        s = self.s
        self.keys("V", "V", "i")
        c = draw(s, 112, 32)
        cells = [xy for xy, hit in c.hits.items() if hit == ("event", s.index)]
        self.assertGreater(len({y for x,y in cells}), 2)
        self.assertIn("25¢", "".join(c.lines(False)))
        x, y = min(cells)
        mouse_event(s, c, ("down", x, y))
        mouse_event(s, c, ("up", x, y-1))
        self.assertEqual(s.note["pitch"], 69.25)
        self.assertEqual(s.current["edit"]["pitchEdit"], {"cents":25})
        self.keys("p", "up")
        self.assertAlmostEqual(s.current["edit"]["pitchEdit"]["hz"], 440*2**(1/24))
        self.keys("p", "down")
        self.assertAlmostEqual(s.note["pitch"], 69.25)
        self.keys("\x7f", "esc")
        self.assertFalse(s.layer)
        for source in ["project.nix", "pure.nix"]:
            other = self.open(TUNING / source)
            other.action("right")
            for _ in range(5):
                other.action("V")
            self.assertEqual(other.scale, .01)
            for w, h in ((48,16), (80,24), (112,32)):
                for tab in range(4):
                    other.tab = tab
                    self.assertTrue(all(width(line)==w for line in draw(other,w,h).lines(False)))

    def test_preview_and_restore(self):
        s = self.s
        self.keys(*"itcents=25 glide=-50 vib=5,12\r")
        self.assertEqual(s.note["pitch"], 69.25)
        self.assertIsNone(s.pitch_input)
        before = s.snapshot()
        self.keys(*"tbend=0:0,0:5\r")
        self.assertTrue(s.message)
        self.assertEqual(before, s.snapshot())
        self.keys("esc")
        takes = []
        for key in "ab":
            self.keys(key)
            self.assertIsNotNone(s.player.job, s.message)
            path, report = s.player.job.result(timeout=8)
            audio, rate = sf.read(path)
            self.assertEqual(rate, 44100)
            self.assertTrue(np.isfinite(audio).all())
            takes.append(audio)
        self.assertTrue(np.any(takes[0] != takes[1]))
        self.keys("\r", "u")
        self.assertFalse(s.layer)
        self.keys("r")
        self.assertEqual(s.snapshot(), before)
        again = self.open(s.project.path, s.save(self.out))
        self.assertEqual(again.note, s.note)
        self.keys(*"itmotion=off\r")
        self.assertNotIn("pitchMotion", s.note)
        self.keys("esc")
        self.assertEqual(s.snapshot(), before)

    def test_degree_replay_and_repair(self):
        self.s = s = self.open(TUNING / "project.nix")
        self.keys(*(["right"]*4), *"itdegrees=1\r\r")
        self.assertEqual(s.current["ref"]["event"], "third")
        self.s = t = self.open(TUNING / "pure.nix", s.save(self.out))
        self.assertEqual(t.checks[0]["code"], "changed-scale")
        self.keys(" ")
        self.assertFalse(t.player.active)
        self.keys("esc", *(["right"]*4), *":retarget 1\r")
        self.assertFalse(t.result["issues"], t.message)
        self.assertEqual(frequency(t.note), 660)
        self.keys("u")
        self.assertTrue(t.result["issues"])
