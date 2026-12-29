"""Resolved Nix meters, independent editor coordinates and event identity."""
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from evaluate import ROOT
from lab import beat
from project import Project, TimelineError, binding, select
from tempo_map import rational
from test_project import command
from timeline import MarkerReview, bar_start, coordinate, locate, parse_patch, parse_position

STUDY = ROOT/"examples/timeline/accents.nix"


class MeterTests(unittest.TestCase):
    def test_boundaries_and_generated_pulses(self):
        project = Project(STUDY)
        rows = project.timeline["signatures"]
        starts = [0, 1, 2.5, 5.5, 7, 10, 13.5, 19, 22, 24]
        for bar, q in enumerate(starts):
            self.assertEqual(bar_start(rows, bar), q)
            self.assertEqual(locate(rows, Fraction(q))[1:], (bar, 4 if bar == 0 else 1))
        self.assertEqual(rows[4]["groups"], [5, 6])
        self.assertEqual(rows[4]["grouping"], [[3, 2], [3, 3]])
        notes = [e["effective"] for e in project.original["events"]]
        self.assertEqual([beat(e["at"]) for e in notes],
                         [0, 1, 2, 2.5, 3.5, 4.5, 5.5, 7, 8.5, 10, 11, 12,
                          13.5, 15, 16, 17.5, 19, 20, 21, 22, 23])
        self.assertEqual([e["velocity"] for e in notes[12:16]], [0.88, 0.45, 0.68, 0.45])
        self.assertEqual(beat(notes[-1]["duration"]), Fraction(1, 2))
        for loc in ("bar 1 beat 3", "bar 1 beat 2 offset 1/2", "bar 3 beat 2", "bar 0 beat 1"):
            self.assertIsNone(parse_position(rows, loc.split())[1])

    def test_pickup_offset_and_q_roundtrip(self):
        p = Project(STUDY)
        p = p.revise(parse_patch(p, "meter", "6/8 3+3 at bar 0 pickup 1 as start"))
        rows = p.timeline["signatures"]
        self.assertEqual(coordinate(rows, 0), dict(bar=0, beat=2, offset=dict(num=1, den=2)))
        self.assertEqual(parse_position(rows, "bar 0 beat 2".split())[1], 0)
        self.assertIsNone(parse_position(rows, "bar 0 beat 2 offset 0".split())[1])
        for i in range(288):
            q = Fraction(i, 12)
            pos = coordinate(rows, q)
            words = f'bar {pos["bar"]} beat {pos["beat"]} offset {rational(pos["offset"])}'
            self.assertEqual(parse_position(rows, words.split()), (pos, q))

    def test_cut_preserves_notes_and_rechecks_followers(self):
        p = Project(STUDY.with_name("project.nix"))
        cut = parse_patch(p, "meter", "3/4 at q 5/2 as cut")
        changed = p.revise(cut)
        self.assertEqual(changed.original, p.original)
        self.assertEqual(changed.clock.positions[-1], Fraction(11, 2))
        fixed = p.revise(parse_patch(p, "tempo", "60 at q 8 as slow"))
        self.assertEqual(fixed.revise(cut).clock, fixed.clock)
        prior = p.revise(parse_patch(p, "tempo", "60 at bar 1 beat 4 as slow"))
        with self.assertRaisesRegex(TimelineError, "missing-beat") as caught:
            prior.revise(cut)
        review = MarkerReview(prior, [], cut, caught.exception.issues)
        for choice, q in [("fixed", 3), ("group", 2), ("next", Fraction(5, 2))]:
            self.assertEqual(review.repair({"tempos": {"slow": choice}}).clock.positions[-1], q)

    def test_regrouping_and_reopening(self):
        p = Project(STUDY)
        ref = "keys/bar-5/accents/hit-2"
        event = select(p.original["events"], ref)
        regroup = p.revise(parse_patch(p, "meter", "7/8 3+2+2 at bar 5"))
        layer = [binding(event, {"transpose": 1}, "follow")]
        result = regroup.resolve(layer)["after"]
        self.assertFalse(result["issues"])
        moved = select(result["events"], ref)["effective"]
        self.assertEqual(beat(moved["at"]), Fraction(23, 2))
        self.assertEqual(moved["pitch"], event["effective"]["pitch"] + 1)
        exact = regroup.resolve([binding(event, {"transpose": 1}, "exact")])["after"]
        self.assertEqual(exact["issues"][0]["code"], "changed-snapshot")
        with tempfile.TemporaryDirectory() as tmp:
            saved = Path(tmp)/"session.json"
            regroup.save(saved, layer)
            reopened, edits = Project.open_session(STUDY, saved)
            self.assertEqual(reopened.resolve(edits)["after"], result)

    def test_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi, wave = Path(tmp)/"study.mid", Path(tmp)/"study.wav"
            command(STUDY, "midi", midi)
            command(STUDY, "render", wave)
            samples, rate = sf.read(wave)
            self.assertEqual(rate, 44100)
            self.assertGreaterEqual(len(samples), rate*47/4)
            self.assertTrue(np.isfinite(samples).all())
            self.assertGreater(np.max(np.abs(samples)), 0)
            at, markers = 0, []
            for msg in mido.MidiFile(midi).tracks[0]:
                at += msg.time
                if msg.type == "time_signature":
                    markers.append((at, msg.numerator))
            self.assertEqual(markers, [(0, 4), (1200, 3), (2640, 6), (4800, 7),
                                       (6480, 11), (9120, 3), (10560, 2)])
