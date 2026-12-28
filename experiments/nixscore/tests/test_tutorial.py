"""Keep the score and audio examples in the user manual independently playable."""
from fractions import Fraction
import unittest

import numpy as np

from evaluate import ROOT
from lab import address, beat
from production import render_project
from project import Project


def example(name):
    return Project(ROOT / "examples/tutorial" / (name + ".nix"))


class TutorialTests(unittest.TestCase):
    def test_three_instruments_share_the_same_phrase(self):
        expected = None
        for name in ("solo", "wave", "glass"):
            project = example(name)
            events = project.original["events"]
            notes = {address(e["ref"]): e["effective"] for e in events}
            score = {key: (beat(n["at"]), beat(n["duration"]), n["pitch"], n["velocity"])
                     for key, n in notes.items()}
            if expected is None:
                expected = score
            self.assertEqual(score, expected)
            self.assertEqual(len(score), 6)
            self.assertEqual(score["lead/brook/drop"], (Fraction(5, 2), Fraction(1, 2), 76, .76))
            self.assertEqual(score["lead/brook/high"][:2], (1, Fraction(1, 2)))
            self.assertEqual(score["lead/brook/low"][:2], (1, 1))
            audio = render_project(project.original, project.bpm, project.mix)
            self.assertEqual(audio.shape, (105840, 2))
            self.assertTrue(0 < np.max(abs(audio)) < 1)
            self.assertEqual(np.array_equal(audio[:, 0], audio[:, 1]), name != "glass")

    def test_three_repeats_and_half_beat_return(self):
        trio, mix = example("arrangement"), example("mix")
        self.assertEqual(trio.original, mix.original)
        notes = {address(e["ref"]): e["effective"] for e in trio.original["events"]}
        self.assertEqual(len(notes), 36)
        self.assertEqual([notes[f"lead/{part}/brook/drop"]["pitch"] for part in "abc"], [76, 81, 76])
        self.assertEqual(beat(notes["lead/c/brook/drop"]["at"]), Fraction(21, 2))
        dry, wet = [render_project(mix.original, mix.bpm, mix.mix.monitor(bus))
                    for bus in ("dry", "wet")]
        master = render_project(mix.original, mix.bpm, mix.mix)
        self.assertEqual(len(master) - len(dry), 13230)
        self.assertFalse(wet[:13230].any())
        self.assertTrue(wet[13230:26460].any())
        np.testing.assert_array_equal(master, np.pad(dry, ((0, 13230), (0, 0))) + wet)
