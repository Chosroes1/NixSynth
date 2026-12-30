"""Listen to the complete key, neighboring legato changes and pedal tail."""
from pathlib import Path
import unittest

import numpy as np
import soundfile as sf

from studio import Study, address, draw
from production import render_project

SOURCE = Path(__file__).resolve().parents[1] / "nixscore/examples/touch/project.nix"


class ExpressionUI(unittest.TestCase):
    def setUp(self):
        self.s = Study(project=SOURCE, silent=True)
        self.addCleanup(self.s.player.close)

    def select(self, target):
        s = self.s
        s.index = next(i for i,e in enumerate(s.events) if address(e["ref"]) == target)
        s.reveal()
        return "\n".join(draw(s, 128, 35).lines(False))

    def clip(self, key):
        s = self.s
        s.action(key)
        self.assertIsNotNone(s.player.job, s.message)
        path, report = s.player.job.result(timeout=8)
        left, right = report["window"]
        audio, rate = sf.read(path)
        self.assertEqual((rate,len(audio)), (44100,right-left))
        current = s if key == "b" else s.edit_base
        full = render_project(current.result, current.bpm, current.project.mix)
        np.testing.assert_allclose(audio, full[left:right], atol=2**-23, rtol=0)
        return left, right, audio

    def test_gain_draft_and_undo(self):
        s = self.s
        target = "wind/air/rise"
        self.assertIn("Gain ", self.select(target))
        for key in "itgain=0:1,0.5:0.15,1:1\r":
            s.action(key)
        self.assertEqual(s.current["edit"]["gainCurve"], [[0,1],[.5,.15],[1,1]])
        a = self.clip("a")[2]
        b = self.clip("b")[2]
        self.assertTrue(np.any(a != b))
        np.testing.assert_array_equal(a[73206:], b[73206:])
        s.action("\r")
        s.action("u")
        self.assertFalse(s.layer)
        s.action("r")
        self.assertEqual(s.note["touch"]["gain"][1][1], .15)
        original = s.snapshot()
        for key in "itgain=0:1,0:0\r":
            s.action(key)
        self.assertTrue(s.message)
        self.assertEqual(s.snapshot(), original)

    def test_pedal_clip(self):
        text = self.select("keys/drops/left")
        self.assertIn("key↑ 13/2  rel 19/2", text)
        for k in ["i", "up", "k"]:
            self.s.action(k)
        self.assertIn("KEEP SCORE OFF", "".join(draw(self.s, 128, 35).lines(False)))
        left, right, a = self.clip("a")
        self.assertEqual(right, 411012)
        x, y, b = self.clip("b")
        self.assertEqual((x,y), (left,right))
        self.assertTrue(np.any(a[-8000:] != b[-8000:]))
        self.s.action("esc")
        self.assertFalse(self.s.layer)

    def test_legato_clip_covers_previous_key(self):
        self.assertIn("legato", self.select("wind/air/crest"))
        self.s.action("i")
        self.s.action("right")
        left, right, a = self.clip("a")
        self.assertLess(left, 66150)
        x, y, b = self.clip("b")
        self.assertEqual((x,y), (left,right))
        self.assertTrue(np.any(a[:110250-left] != b[:110250-left]))
        self.s.action("esc")
        self.assertIn("legatoFrom", self.s.current["playing"])
