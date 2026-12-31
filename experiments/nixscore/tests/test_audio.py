from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from evaluate import evaluate
from pluck import RATE, RELEASE, beats, bounds, compare, frame, render, render_pair, synthesize


class PluckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = evaluate("examples/lanterns.nix")
        cls.bpm = cls.study["bpm"]
        cls.a = render(cls.study["before"], cls.bpm)
        cls.b = render(cls.study["after"], cls.bpm)
        cls.changed, = [e for e in cls.study["after"]["events"] if e["edit"]]

    def test_isolation(self):
        start, off, end = bounds(self.changed["effective"], self.bpm)
        self.assertEqual(start, frame(Fraction(8), self.bpm))
        self.assertEqual(end - off, round(RELEASE * RATE))
        np.testing.assert_array_equal(self.a[:start], self.b[:start])
        np.testing.assert_array_equal(self.a[end:], self.b[end:])
        self.assertGreater(np.max(np.abs(self.b - self.a)), 0.1)
        # Bound the whole-piece RMS difference in dB.
        self.assertLess(abs(10 * np.log10(np.mean(self.a**2) / np.mean(self.b**2))), 0.001)

    def test_reuse_is_bit_exact(self):
        a, b, reused = render_pair(self.study)
        self.assertEqual(reused, 35)
        np.testing.assert_array_equal(a, self.a)
        np.testing.assert_array_equal(b, self.b)

    def test_gate_rounding_controls_reuse(self):
        # At 108 BPM one third of a beat is 8166 2/3 frames. Starting at
        # another third changes the rounded gate by one frame.
        base = dict(self.changed, effective=self.changed["inherited"])
        for offset, expected in [(9, 1), ({"num": 25, "den": 3}, 0)]:
            at = offset if isinstance(offset, dict) else {"num": offset, "den": 1}
            moved = dict(base, effective=dict(base["effective"], at=at))
            study = dict(bpm=self.bpm, before=dict(self.study["before"], events=[base]),
                         after=dict(self.study["after"], events=[moved]))
            _, b, reused = render_pair(study)
            self.assertEqual(reused, expected)
            np.testing.assert_array_equal(b, render(study["after"], self.bpm))

    def test_mute_and_identity_change(self):
        base = dict(self.changed, effective=self.changed["inherited"])
        other = dict(base, ref=dict(base["ref"], path=["other"]))
        before = dict(self.study["before"], events=[base, other])
        after = dict(self.study["after"], events=[other, dict(base, muted=True)])
        a, b, reused = render_pair(dict(before=before, after=after, bpm=self.bpm))
        self.assertEqual(reused, 0)
        np.testing.assert_array_equal(a, render(before, self.bpm))
        np.testing.assert_array_equal(b, render(after, self.bpm))

    def test_reproducible(self):
        np.testing.assert_array_equal(self.b, render(self.study["after"], self.bpm))

    def test_changing_pick_preserves_energy_but_changes_spectrum(self):
        event = self.changed
        start, off, end = bounds(event["effective"], self.bpm)
        a, b = [synthesize(event[k], event["ref"], off - start, end - start)
                for k in ("inherited", "effective")]
        self.assertAlmostEqual(np.sum(a**2), np.sum(b**2), places=8)
        harmonics = []
        for audio in [a, b]:
            spectrum = np.abs(np.fft.rfft(audio[:, 0], n=RATE))
            harmonics.append(spectrum[880] / spectrum[440])
        self.assertGreater(harmonics[0], 2 * harmonics[1])

    def test_tail_and_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats = compare(self.study, Path(tmp))
            self.assertEqual(stats["A"]["frames"], 392980)
            self.assertGreater(len(self.a), frame(beats(self.study["after"]["length"]), self.bpm))
            self.assertLess(stats["B"]["peak"], 0.86)
            for name in ["A", "B"]:
                self.assertGreater(min(stats[name]["rms"]), 0.1)
            self.assertEqual(stats, compare(self.study, Path(tmp)))
            a, b, delta = [sf.read(Path(tmp) / f"{name}.wav")[0]
                           for name in ("A", "B", "B-minus-A")]
            np.testing.assert_allclose(b - a, delta, atol=2**-23, rtol=0)

    def test_preserve_existing_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "B.wav"
            dest.write_bytes(b"previous")
            with self.assertRaises(FileExistsError):
                compare(self.study, Path(tmp))
            self.assertEqual(dest.read_bytes(), b"previous")
            self.assertFalse((dest.parent / "A.wav").exists())

    def test_reject_bad_parameter_and_unbounded_length(self):
        for update in [dict(params={"pick": 2}), dict(duration={"num": 120, "den": 1})]:
            event = dict(self.changed, effective=dict(self.changed["effective"], **update))
            with self.assertRaises(ValueError):
                render(dict(self.study["after"], events=[event]), self.bpm)

    def test_mute_and_blocked_render(self):
        event = dict(self.changed, muted=True)
        result = dict(self.study["after"], events=[event])
        self.assertFalse(np.any(render(result, self.bpm)))
        with self.assertRaises(ValueError):
            render(dict(result, issues=[{"code": "missing-target"}]), self.bpm)

    def test_absolute_frame_rounding(self):
        # The third triplet must end exactly on the beat.
        bpm = 131
        durations = [frame(Fraction(i + 1, 3), bpm) - frame(Fraction(i, 3), bpm)
                     for i in range(3)]
        self.assertEqual(sum(durations), frame(Fraction(1), bpm))
        self.assertNotEqual(3 * durations[0], sum(durations))


class InstrumentDefaultsTests(unittest.TestCase):
    def test_explicit_defaults_preserve_every_sample(self):
        ref = dict(path=["solo"], pattern="probe", event="held")
        for engine in ("pluck", "reed", "kick", "snare", "hat", "table"):
            params = dict(pick=.24, pan=0, decay=.3)
            if engine == "table":
                params["cycle"] = [0, .5, 1, .5, 0, -.5, -1, -.5]
            note = dict(engine=engine, pitch=60, velocity=.7, params=params)
            defaults = dict(attack=.00085, release=.3)
            if engine in ("pluck", "reed"):
                defaults["harmonics"] = 40
            for sustain in (0, 2000):
                gate = 4000
                size = gate + sustain + 13230
                base = synthesize(note, ref, gate, size, sustain=sustain)
                for explicit in (dict(release=.3), defaults):
                    with self.subTest(engine=engine, sustain=sustain, explicit=explicit):
                        other = dict(note, params={**params, **explicit})
                        np.testing.assert_array_equal(base, synthesize(other, ref, gate, size, sustain=sustain))

    def test_nix_track_and_note_defaults_match_on_disk(self):
        from test_project import command
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            params = "{ pick = 0.24; decay = 0.3; pan = 0; attack = 0.00085; release = 0.3; harmonics = 40; }"
            template = """{ lib }: lib.project {
              id = "defaults"; title = "Defaults"; bpm = 120;
              tracks.lead = {
                INSTRUMENT
                score = lib.line "bar" [ (lib.note "one" { pitch = 60; OVERRIDE } 1) ];
              };
              mix = { tracks, ... }: { nodes = {}; output = tracks.lead; };
            }"""
            outputs = []
            for name, instrument, override in [
                    ("plain", "", ""),
                    ("track", 'instrument = lib.instrument "pluck" ' + params + ";", ""),
                    ("note", "", "velocity = 0.7; params = " + params + ";")]:
                score = d / (name + ".nix")
                score.write_text(template.replace("INSTRUMENT", instrument).replace("OVERRIDE", override))
                for options in ([], ["--stream"]):
                    path = d / f"{len(outputs)}.wav"
                    command(score, "render", path, *options)
                    outputs.append(path.read_bytes())
            self.assertEqual(len(set(outputs)), 1)


class GainStudyTests(unittest.TestCase):
    def test_only_the_normalization_divisor_changes(self):
        from bench_gain import SOURCE, generate
        from production import INPUT_GAIN
        from project import Project
        from pluck import plan
        p = Project(SOURCE)
        voices, _ = plan(p.original, p.clock)
        first = min(voices, key=lambda v: v.start)
        sounds = {(case, method, side): audio for case, method, side, audio, _ in generate()}
        np.testing.assert_array_equal(sounds["release", "whole", "B"], first.sound() * INPUT_GAIN)
        for case in ("release", "gate", "damped"):
            for method in ("fixed", "reference", "whole"):
                a, b = [sounds[case, method, s] for s in "AB"]
                before = first.off
                self.assertEqual(np.array_equal(a[:before], b[:before]), method != "whole")
                self.assertFalse(np.array_equal(a[before:], b[before:len(a)]))
        for method in ("fixed", "reference", "whole"):
            np.testing.assert_array_equal(sounds["velocity", method, "A"] / 2,
                                          sounds["velocity", method, "B"])

    def test_wav_readback_and_offline_player(self):
        import json
        import shutil
        import subprocess
        import sys
        from evaluate import ROOT
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "takes"
            command = [sys.executable, "-B", ROOT / "bench_gain.py", d]
            subprocess.run(command, check=True, capture_output=True)
            raw = (d / "report.json").read_bytes()
            report = json.loads(raw)
            self.assertEqual(len(list(d.glob("*.wav"))), 30)
            for case, values in report["cases"].items():
                for method, row in values.items():
                    a, b = [sf.read(d / row[s]["file"])[0][:report["prefixFrames"]] for s in "AB"]
                    self.assertAlmostEqual(row["prefixDb"], 10*np.log10(np.mean(b*b)/np.mean(a*a)))
                    self.assertEqual(np.array_equal(a,b), row["firstChangedFrame"] >= len(a))
            self.assertAlmostEqual(report["cases"]["release"]["whole"]["prefixDb"], 1.91, places=2)
            self.assertLess(report["cases"]["pick"]["fixed"]["prefixDb"], -7)
            self.assertLess(abs(report["cases"]["pick"]["reference"]["prefixDb"]), .1)
            if shutil.which("node"):
                subprocess.run(["node", ROOT / "tests/gain.cjs", d], check=True)
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual((d / "report.json").read_bytes(), raw)
