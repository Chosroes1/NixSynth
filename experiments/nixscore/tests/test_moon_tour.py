"""The bundled excerpt runs without the source MIDI. Import tests use synthetic data."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import mido
import numpy as np
import soundfile as sf

import moon_tour as demo
from lab import beat
from pluck import RATE
from project import Project


def fixture():
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    for i in range(12):
        midi.add_track("welcome to moon tour(KR.Palto47)" if not i else f"track {i}")
    midi.tracks[0].extend([
        mido.MetaMessage("set_tempo", tempo=500000),
        mido.MetaMessage("set_tempo", tempo=250000, time=1440),
        mido.MetaMessage("end_of_track", time=480),
    ])
    midi.tracks[6].extend([
        mido.Message("control_change", control=11, value=80),
        mido.Message("note_on", note=60, velocity=100, time=480),
        mido.Message("note_on", note=60, velocity=90, time=120),
        mido.Message("note_off", note=60, time=120),
        mido.Message("note_off", note=60, time=240),
    ])
    midi.tracks[9].extend([
        mido.Message("note_on", note=36, velocity=80, time=960),
        mido.Message("note_off", note=36, time=120),
    ])
    return midi


class MoonTourTests(unittest.TestCase):
    def test_public_excerpt_includes_the_sustained_tonic(self):
        # A clean copy must work with just the published Nix sources.
        with tempfile.TemporaryDirectory() as folder:
            for name in ("project.nix", "score.nix", "events.nix", "voice.nix"):
                shutil.copyfile(demo.TEMPLATES / name, Path(folder) / name)
            project = Project(Path(folder) / "project.nix")
        self.assertTrue(project.id.startswith(f"moon-tour-{demo.START}-{demo.LENGTH}-"))
        self.assertEqual((project.bpm, beat(project.original["length"])), (158, 32))
        events = project.original["events"]
        self.assertEqual((len(project.tracks), len(events)), (9, 839))
        lead = [e["effective"] for e in events if e["effective"]["track"] == "lead"]
        ending = [(n["pitch"] % 12, beat(n["duration"])) for n in lead if beat(n["at"]) >= 28]
        self.assertEqual(ending, [(6, 3.5), (6, 3.5)])
        # Preserve the old MIDI-derived identities and the two intervening CCs.
        clav = {e["ref"]["event"]: e["effective"] for e in events
                if e["effective"]["track"] == "clav"}
        self.assertEqual((clav["m809"]["offOrder"], clav["m809"]["expression"]), (813, 127))
        self.assertEqual((clav["m815"]["offOrder"], clav["m815"]["expression"]), (817, 88))
        piano = next(e["effective"] for e in events if e["ref"]["pattern"] == "track-1"
                     and e["ref"]["event"] == "m517")
        self.assertEqual(beat(piano["at"]) + beat(piano["duration"]), 4.5)

    def test_reject_unrelated_source_and_unsafe_cuts(self):
        midi = fixture()
        with self.assertRaisesRegex(ValueError, "12-track"):
            demo.prepare(mido.MidiFile())
        with patch.object(demo, "START", 1), patch.object(demo, "LENGTH", 3):
            with self.assertRaisesRegex(ValueError, "constant-tempo"):
                demo.prepare(midi)
        midi.tracks[6][2].time = 470
        with patch.object(demo, "START", 1), patch.object(demo, "LENGTH", 2):
            with self.assertRaisesRegex(ValueError, "boundary"):
                demo.prepare(midi)

    def test_preview_preserves_overlap_and_full_render_uses_source_clock(self):
        with tempfile.TemporaryDirectory() as d, patch.object(demo, "START", 1), \
                patch.object(demo, "LENGTH", 2), patch.object(demo, "ROOT", Path(d)/"src"/"nixscore"):
            path = Path(d) / "fixture.mid"
            fixture().save(path)
            original = path.read_bytes()
            report = demo.build(path, full=True)
            self.assertEqual(path.read_bytes(), original)
            self.assertTrue((Path(report["directory"]) / "score.nix").is_file())
            self.assertFalse((Path(report["directory"]) / "notes.json").exists())
            self.assertEqual(report["excerptNotes"], 3)
            self.assertEqual(report["bpm"], 120)
            self.assertEqual(report["tracks"], ["lead", "drums"])
            notes = [e["effective"] for e in Project(Path(report["project"])).original["events"]]
            self.assertEqual([n["engine"] for n in notes], ["reed", "reed", "kick"])
            self.assertEqual(notes[0]["at"]["num"], 0)
            self.assertAlmostEqual(notes[0]["velocity"], .86 * 100 * 80 / 127**2)
            self.assertEqual(report["full"]["frames"], RATE * 7 // 4)
            samples, rate = sf.read(report["full"]["path"])
            self.assertEqual(rate, RATE)
            self.assertFalse(samples[:RATE//2].any())
            self.assertGreater(np.max(abs(samples[RATE//2:])), 0)
