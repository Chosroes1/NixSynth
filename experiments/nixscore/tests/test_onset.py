"""Cross-check onset rules at the session, MIDI, cache and offline page boundaries."""
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import numpy as np

from bench_onset import query, run
from evaluate import ROOT
from midi_export import performance
from pluck import beats, bounds, render
from stems import StemCache, project_tracks
from test_project import command


def shifted(by):
    session = query("session", version="A")
    step, = session["steps"]
    step["members"] = [m for m in step["members"] if m["ref"]["event"] == "step-1"]
    step["params"]["by"] = dict(num=by.numerator, den=by.denominator)
    return query("render", session=session)


def midi(take):
    tracks = sorted(set(project_tracks(take["after"])[1]))
    return performance(dict(take, tracks=tracks))[0].tracks[tracks.index("glass") + 1]


class OnsetTests(unittest.TestCase):
    def test_reference_and_playback(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            report = run(directory)
            self.assertEqual(report["transitions"]["A"]["stem"]["synthesized"], 10)
            self.assertEqual(report["transitions"]["B"]["stem"]["reasons"], ["gate"])
            self.assertEqual(report["reusedVoices"], 445)
            self.assertEqual(report["isolated"]["firstDifference"], 5302)
            project = ROOT / "examples/onset/estuary.nix"
            trace = command(project, "trace", report["targets"][-1])
            self.assertEqual(trace["steps"][-1]["op"], "onset")
            self.assertEqual(beats(trace["effective"]["at"]), Fraction(155, 3))
            if shutil.which("node"):
                subprocess.run(["node", ROOT / "tests/listen.cjs", directory, "4 个音", "3/8 → 5/24"],
                               check=True, stdout=subprocess.PIPE)

    def test_crossing_and_retrigger(self):
        # E5 moves past two later attacks, ending exactly at the next E5.
        take = shifted(Fraction(9, 8))
        tick = 0
        at_boundary = []
        for msg in midi(take):
            tick += msg.time
            if tick == 50 * 480:
                at_boundary.append((msg.type, msg.note))
        self.assertEqual(at_boundary, [("note_off", 76), ("note_on", 76)])
        original = query("render", version="original")
        cache = StemCache()
        for item in (original, take, original):
            ordered, names = project_tracks(item["after"])
            bpm = item["bpm"]
            warm = cache.prepare(ordered, bpm, names)
            cold = StemCache().prepare(ordered, bpm, names)
            np.testing.assert_array_equal(warm["glass"], cold["glass"])
        moved, = [e for e in take["after"]["events"] if e["onsetPath"]]
        window = (bounds(moved["inherited"], bpm)[0], bounds(moved["effective"], bpm)[2])
        self.assertEqual(cache.report["current"]["tracks"]["glass"]["window"], window)

    def test_midi_limits(self):
        overlap = shifted(Fraction(3, 2))
        self.assertFalse(overlap["after"]["issues"])
        with self.assertRaisesRegex(ValueError, "Overlapping MIDI pitch"):
            midi(overlap)
        with self.assertRaisesRegex(ValueError, "PPQ"):
            midi(shifted(Fraction(1, 7)))

    def test_blocked_move_cannot_play(self):
        session = query("session", version="A")
        step, = session["steps"]
        step["params"]["by"] = dict(num=25, den=2)
        take = query("render", session=session)
        result = take["after"]
        issue, = result["issues"]
        self.assertEqual(issue["code"], "onset-outside-score")
        self.assertEqual(issue["at"], result["length"])
        self.assertTrue(all(e["inherited"] == e["effective"] for e in result["events"]))
        with self.assertRaises(ValueError):
            midi(take)
        with self.assertRaises(ValueError):
            render(result, take["bpm"])
        ordered, names = project_tracks(result)
        with self.assertRaises(ValueError):
            StemCache().prepare(ordered, take["bpm"], names)
