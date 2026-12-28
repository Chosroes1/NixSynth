"""Independent checks at the score, MIDI, frame and cache boundaries."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import mido
import numpy as np

from bench_articulation import query, study, target
from check_articulation_midi import check
from evaluate import ROOT
from midi_export import performance
from pluck import bounds, render
from stems import StemCache, project_tracks


def override(value, swap=False):
    session = query("pair", "session", swap=swap)
    session["steps"].append(dict(session["steps"][0], name="setGate", id="manual",
                                 params={"value": value}))
    return query("pair", "render", session=session)


def midi(take):
    return performance(dict(take, title="Gates", tracks=["keys"]))[0]


class ArticulationTests(unittest.TestCase):
    def test_files_and_offline_page(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            report = study(folder, "pair")
            self.assertEqual(report["midi"], dict(ppq=480, on=4920, off=[5080, 5000]))
            self.assertEqual(report["reusedVoices"], 14)
            self.assertEqual(report["stem"]["synthesized"], 2)
            self.assertFalse(report["feedbackAfterRelease"])
            self.assertEqual(report["isolated"]["firstDifference"], 4084)
            if shutil.which("node"):
                subprocess.run(["node", ROOT / "tests/listen.cjs", folder,
                                report["target"], "1/3 → 1/6"], check=True, stdout=subprocess.PIPE)

    def test_masked_order_and_subframe_change_reuse(self):
        cache = StemCache()
        a = override({"num": 1, "den": 4})
        b = override({"num": 2, "den": 8}, swap=True)
        c = override({"num": 250001, "den": 1000000})
        self.assertNotEqual(target(a)["articulationPath"], target(b)["articulationPath"])
        self.assertEqual(target(a)["effective"], target(b)["effective"])
        self.assertNotEqual(target(a)["effective"], target(c)["effective"])
        for take in (a, b, c):
            ordered, names = project_tracks(take["after"])
            stem = cache.prepare(ordered, take["bpm"], names).stems["keys"]
            if take is a:
                original = stem
            else:
                self.assertIs(stem, original)
                self.assertEqual(cache.report["current"]["tracks"]["keys"]["synthesized"], 0)
        with self.assertRaisesRegex(ValueError, "PPQ"):
            midi(c)

    def test_overlap_and_tail_beyond_end_in_both_directions(self):
        short = query("pair", "render")
        long = override(2)
        self.assertEqual(long["after"]["length"], short["after"]["length"])
        start, off, end = bounds(target(long)["effective"], long["bpm"])
        audio = render(long["after"], long["bpm"])
        self.assertGreater(off, 294000)
        self.assertEqual(len(audio), end)
        self.assertTrue(audio[off:].any())
        with self.assertRaisesRegex(ValueError, "Overlapping MIDI pitch"):
            midi(long)
        cache = StemCache()
        for index, take in enumerate([short, long, short]):
            score, names = project_tracks(take["after"])
            warm = cache.prepare(score, take["bpm"], names)
            cold = StemCache().prepare(score, take["bpm"], names)
            self.assertEqual(warm.frames, cold.frames)
            np.testing.assert_array_equal(warm["keys"], cold["keys"])
            if index:
                row = cache.report["current"]["tracks"]["keys"]
                self.assertEqual(row["window"], (start, end))
                self.assertEqual(row["reasons"], ["gate"])

    def test_release_before_retrigger_at_equal_tick(self):
        track = midi(override({"num": 3, "den": 4})).tracks[1]
        tick = 0
        same = []
        for message in track:
            tick += message.time
            if tick == 11 * 480:
                same.append(message.type)
        self.assertEqual(same, ["note_off", "note_on"])

    def test_invalid_step_blocks_output(self):
        session = query("pair", "session")
        session["steps"][0]["params"]["factor"] = 0
        take = query("pair", "render", session=session)
        self.assertEqual(take["after"]["issues"][0]["code"], "invalid-rule-parameters")
        self.assertEqual(take["groups"][1]["upstream"], ["half"])
        with self.assertRaises(ValueError):
            render(take["after"], take["bpm"])
        with self.assertRaises(ValueError):
            midi(take)
        score, names = project_tracks(take["after"])
        with self.assertRaises(ValueError):
            StemCache().prepare(score, take["bpm"], names)

    def test_import_recalculates_release_across_tempo_change(self):
        track = mido.MidiTrack([
            mido.Message("note_on", note=60, velocity=88),
            mido.Message("note_on", note=60, velocity=70, time=2),
            mido.Message("note_on", note=60, velocity=0, time=6),
            mido.Message("note_off", note=60, velocity=47, time=12),
            mido.Message("note_on", note=61, time=1),
            mido.Message("note_off", note=61, time=3),
            mido.MetaMessage("end_of_track", time=4),
        ])
        tempo = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=900000, time=6),
                                mido.MetaMessage("end_of_track")])
        source = mido.MidiFile(type=1, tracks=[tempo, track], ticks_per_beat=97)
        self.assertEqual(check(source), dict(messages=9, paired=3, shortened=2))
        self.assertEqual([m.time for m in track], [0, 2, 6, 12, 1, 3, 4])
