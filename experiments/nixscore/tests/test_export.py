from pathlib import Path
import tempfile
import unittest

import mido

from evaluate import evaluate
from midi_check import check
from midi_export import performance, write_midi


class PerformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = evaluate("examples/lanterns.nix")
        cls.original = dict(cls.study, after=cls.study["before"])
        cls.ref = next(e["ref"] for e in cls.study["after"]["events"] if e["edit"])

    def test_pick_is_not_encoded(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "study.mid"
            a = write_midi(self.original, path)
            b = write_midi(self.study, path)
            self.assertEqual(a, b)
            self.assertIn("params.pick", b["omitted"])
            self.assertEqual(b["notes"], 36)
            self.assertEqual(b["tempoMicros"], 555556)
            midi = mido.MidiFile(path)
            self.assertTrue(all(sum(e.time for e in track) == 16 * 480 for track in midi.tracks))
            self.assertEqual(check(midi)["counts"]["paired"], 36)

    def test_pitch_affects_only_selected_pair(self):
        shifted = evaluate("session.nix", [{"ref": self.ref, "transpose": 1}])
        a, _ = performance(self.study)
        b, _ = performance(shifted)
        changed = [(x, y) for x, y in zip(a.merged_track, b.merged_track, strict=True) if x != y]
        self.assertEqual([x.type for x, _ in changed], ["note_on", "note_off"])
        for x, y in changed:
            self.assertEqual(x.copy(note=x.note + 1), y)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "study.mid"
            write_midi(self.study, path)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                write_midi(shifted, path)
            self.assertEqual(before, path.read_bytes())

    def test_refuse_ambiguous_or_inexact(self):
        for edit in [dict(shift={"num": 1, "den": 7}), dict(set={"pitch": 69.5}),
                     dict(shift=-4)]:
            with self.assertRaises(ValueError):
                performance(evaluate("session.nix", [dict(edit, ref=self.ref)]))

    def test_retrigger_and_silence(self):
        ref = dict(self.ref, event="spark")
        session = [{"ref": self.ref, "set": {"pitch": 76, "duration": {"num": 3, "den": 4}}}]
        midi, _ = performance(evaluate("session.nix", session))
        at = 0
        boundary = []
        for event in midi.tracks[1]:
            at += event.time
            if at == (8 * 480 + 360):
                boundary.append(event.type)
        self.assertEqual(boundary, ["note_off", "note_on"])
        _, report = performance(evaluate("session.nix", session + [dict(ref=ref, mute=True)]))
        self.assertEqual(report["notes"], 35)
        self.assertEqual(report["skippedSilent"], 1)
