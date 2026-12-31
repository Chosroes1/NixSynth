"""Static pitch from a Nix score through ordinary projects, caches and files."""
from pathlib import Path
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from evaluate import ROOT
from midi_export import write_midi
from pluck import RATE, plan, render_pair
from production import Mixdown, render_project
from project import Project, binding, select
from stems import StemCache, project_tracks
from test_project import command

EQUAL = ROOT / "examples/tuning/project.nix"
PURE = EQUAL.with_name("pure.nix")
THIRD = "solo/intervals/third"


def measured_hz(audio, second):
    """Positive zero crossings in the sustained section, linearly interpolated."""
    x = audio[second*RATE + RATE//5:second*RATE + 4*RATE//5, 0]
    i = np.flatnonzero((x[:-1] < 0) & (x[1:] >= 0))
    t = i - x[i] / (x[i+1] - x[i])
    return (len(t) - 1) * RATE / (t[-1] - t[0])


class TuningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def single(self, pitch):
        path = self.out / "single.nix"
        path.write_text("""{ lib }: lib.project {
          id = "unit"; title = "Unit"; bpm = 120;
          tracks.main.score = lib.occurrence "one" (lib.line "tone" [
            (lib.note "x" (with lib.tuning; %s) 1)
          ]);
        }""" % pitch)
        return Project(path)

    def test_inspect_and_trace(self):
        events = command(EQUAL, "inspect")["events"]
        row = next(e for e in events if e["target"] == THIRD)
        self.assertEqual(row["pitchSource"]["divisions"], 12)
        self.assertEqual(row["pitchSource"]["degree"], 4)
        self.assertAlmostEqual(row["frequencyHz"], 440 * 2**(1/3))
        trace = command(PURE, "trace", THIRD)
        for key in ("origin", "inherited", "effective"):
            self.assertEqual(trace[key]["pitchSource"]["ratios"][1], [5, 4])
            self.assertEqual(trace[key]["frequencyHz"], 550)
        self.assertEqual(trace["ref"]["event"], "third")

    def test_wav_pitch_and_beating(self):
        for file, third in [(EQUAL, 440 * 2**(1/3)), (PURE, 550)]:
            dest = self.out / (file.stem + ".wav")
            report = command(file, "render", dest)
            x, rate = sf.read(dest)
            self.assertEqual(rate, RATE)
            self.assertEqual(x.shape, (488628, 2))
            self.assertTrue(np.isfinite(x).all())
            self.assertTrue(0 < report["peak"] < 1)
            expected = [440, 440 * 2**(1/24), 440 * 2**(1/24),
                        440 * 2**(165/1200), third, 550, 660]
            for i, hz in enumerate(expected):
                self.assertAlmostEqual(measured_hz(x, i), hz, delta=.001)
            # The 550 Hz guide and the third beat only in the equal version.
            rms = np.sqrt(np.mean(x[9*RATE:10*RATE, 0].reshape(100, -1)**2, axis=1))
            contrast = rms.min() / rms.max()
            self.assertTrue(contrast < .15 if file == EQUAL else contrast > .7)

    def test_reload_binding_and_edit_guard(self):
        a, b = Project(EQUAL), Project(PURE)
        self.assertNotEqual(a.snapshot, b.snapshot)
        self.assertEqual([e["ref"] for e in a.original["events"]], [e["ref"] for e in b.original["events"]])
        event = select(a.original["events"], THIRD)
        for mode in ("follow", "exact"):
            session = self.out / mode
            a.save(session, [binding(event, {"set": {"velocity": .4}}, mode)])
            result = b.resolve(b.read(session))["after"]
            if mode == "exact":
                self.assertEqual(result["issues"][0]["code"], "changed-snapshot")
            else:
                self.assertFalse(result["issues"])
                note = select(result["events"], THIRD)["effective"]
                self.assertEqual((note["velocity"], note["frequencyHz"]), (.4, 550))
        for edit in ({"transpose": 1}, {"set": {"pitch": 72}}):
            result = a.resolve([binding(event, edit)])["after"]
            self.assertEqual(result["issues"][0]["code"], "tuned-pitch-edit")
            self.assertIsNone(select(result["events"], THIRD)["edit"])

    def test_retune_cache_and_mix(self):
        cache = StemCache()
        a, b = Project(EQUAL), Project(PURE)
        mix = Mixdown(a.mix, 997)
        for p in (a, b, a):
            result, names = project_tracks(p.original)
            stems = cache.prepare(result, p.clock, names)
            mix.graph = p.mix
            audio = mix.update(result, p.clock, names, stems)
            np.testing.assert_array_equal(audio, render_project(result, p.clock, p.mix))
            if p is b:
                rows = cache.report["current"]["tracks"]
                self.assertEqual(rows["solo"]["reasons"], ["pitch"])
                self.assertEqual(rows["solo"]["window"][0], 4 * RATE)
                self.assertEqual(rows["guide"]["action"], "reused")
                self.assertFalse(mix.report["reused"])
        _, _, reused = render_pair(dict(before=a.original, after=b.original, bpm=a.bpm))
        self.assertEqual(reused, 7)

    def test_same_key_distinct_frequencies_and_equivalent_sources(self):
        cache = StemCache()
        for expr, expected in [("69", "rendered"), ("hz 440", "reused"),
                               ("ratio 57 2 1", "reused"), ("hz 440.00000000000006", "rendered")]:
            p = self.single(expr)
            result, names = project_tracks(p.original)
            voice = plan(result, p.clock)[0][0]
            self.assertEqual(voice.note["pitch"], 69)
            cache.prepare(result, p.clock, names)
            self.assertEqual(cache.report["current"]["tracks"]["main"]["action"], expected)

    def test_midi_precision_and_omissions(self):
        dest = self.out / "tone.mid"
        msg = command(EQUAL, "midi", dest, status=2)
        self.assertIn("Unrepresentable pitch", msg)
        self.assertIn("steady", msg)
        self.assertFalse(dest.exists())
        for expr in ("69.5", "hz 440.00000000000006", "ratio 69 5 4"):
            with self.assertRaisesRegex(ValueError, "Unrepresentable pitch"):
                write_midi(self.single(expr).resolve([]), dest)
            self.assertFalse(dest.exists())
        report = write_midi(self.single("hz 440").resolve([]), dest)
        self.assertIn("pitchSource", report["omitted"])
        self.assertEqual([m.note for m in mido.MidiFile(dest) if m.type == "note_on"], [69])


class HandwrittenPitchTests(unittest.TestCase):
    examples = ROOT / "examples/handwriting"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def test_all_canonical_names_round_trip_to_lib_pitches(self):
        source = self.out / "names.nix"
        source.write_text("""{lib}: lib.project {
          id = "names"; title = "Key names"; bpm = 120;
          tracks.keys.score = lib.line "keys" (map
            (name: lib.note name lib.pitches.${name} (lib.time.fraction 1 12))
            (builtins.attrNames lib.pitches));
        }""")
        rows = command(source, "pitches")["events"]
        self.assertEqual(len(rows), 128)
        self.assertEqual({row["midiKey"] for row in rows}, set(range(128)))
        for row in rows:
            self.assertEqual(row["target"], "keys/keys/" + row["nearestName"])
            self.assertEqual(row["keyStatus"], "exact")
            self.assertEqual(row["offsetCents"], 0)

    def test_names_and_one_local_change(self):
        source = self.examples / "names.nix"
        original = command(source, "pitches")["events"]
        self.assertEqual([e["nearestName"] for e in original], "C4 D4 E4 G4 A4 F4 D4 C4".split())
        out = self.out / "names.mid"
        command(source, "midi", out)
        self.assertEqual([m.note for m in mido.MidiFile(out) if m.type == "note_on"],
                         [60, 62, 64, 67, 69, 65, 62, 60])
        target = "lead/walk/step-2"
        session = self.out / "quarter.json"
        command(source, "pitch", target, "cents=25", "--save", session)
        args = [source, "--session", session, "pitches"]
        changed = command(*args)["events"]
        self.assertEqual([a["target"] for a, b in zip(original, changed, strict=True) if a != b], [target])
        row, = command(*args, target, "--stream")["events"]
        self.assertEqual(row, changed[1])
        self.assertEqual((row["origin"], row["nearestName"], row["midiKey"]), (62, "D4", None))
        self.assertAlmostEqual(row["offsetCents"], 25)

    def test_frequency_projection_and_motion_are_distinct(self):
        source = self.out / "edges.nix"
        source.write_text("""{lib}: lib.project {
          id = "test"; title = "Projection"; bpm = 120;
          tracks.main.score = lib.line "edge" [
            (lib.note "zero" (lib.tuning.cents 36 0) 1)
            (lib.note "tiny" (lib.tuning.hz 440.00000000000006) 1)
            (lib.note "curve" { pitch = 69; pitchMotion = lib.tuning.motion {}; } 1)
            ((lib.note "rest" 60 1) // { velocity = 0; })
          ];
        }""")
        zero, tiny, curve, silent = command(source, "pitches")["events"]
        self.assertEqual(zero["keyStatus"], "fractional-projection")
        self.assertEqual((zero["nearestKey"], zero["offsetCents"]), (36, 0))
        self.assertEqual((tiny["projection"], tiny["keyStatus"]), (69, "nonstandard-frequency"))
        self.assertGreater(tiny["offsetCents"], 0)
        self.assertEqual(curve["keyStatus"], "motion")
        self.assertTrue(all(row["midiKey"] is None for row in (zero, tiny, curve)))
        self.assertTrue(silent["silent"])
        self.assertEqual(silent["midiKey"], 60)

    def test_alias_and_transpose_keep_origin_separate_from_current_key(self):
        source = self.out / "alias.nix"
        source.write_text("""{lib}: let Gb4 = lib.pitches.Fs4;
        in lib.project {
          id = "names"; title = "Alias"; bpm = 120;
          tracks.keys.score = with lib.pitches; lib.transpose 2 (lib.line "walk" [
            (lib.note "a" Fs4 1) (lib.note "b" Gb4 1)
          ]);
        }""")
        rows = command(source, "pitches")["events"]
        self.assertEqual([(r["origin"], r["nearestName"], r["midiKey"]) for r in rows],
                         [(66, "Gs4", 68), (66, "Gs4", 68)])
        layer = self.out / "group.json"
        command(source, "batch", "--at", 1, "--transpose", 1, "--save", layer)
        rows = command(source, "--session", layer, "pitches")["events"]
        self.assertEqual([(r["origin"], r["nearestName"]) for r in rows], [(66, "Gs4"), (66, "A4")])

    def test_four_local_tunings_match_wav_and_bend_readback(self):
        source = self.examples / "colors.nix"
        events = command(source, "pitches")["events"]
        self.assertEqual(len(events), 16)
        self.assertEqual([e["baseHz"] for e in events[::4]], [440] * 4)
        plain, lifted, pure, custom = events[1::4]
        self.assertEqual(plain["midiKey"], 73)
        self.assertAlmostEqual(lifted["baseHz"] / plain["baseHz"], 2 ** (25/1200))
        self.assertEqual(pure["baseHz"], 550)
        self.assertAlmostEqual(custom["baseHz"], 440 * 2 ** (350/1200))
        wav = self.out / "colors.wav"
        command(source, "render", wav)
        audio, rate = sf.read(wav)
        self.assertEqual(rate, RATE)
        for second, event in enumerate(events):
            self.assertAlmostEqual(measured_hz(audio, second), event["baseHz"], delta=.01)
        mid = self.out / "colors.mid"
        self.assertIn("Unrepresentable pitch", command(source, "midi", mid, status=2))
        self.assertFalse(mid.exists())
        report = command(source, "midi", mid, "--bend")["bendApproximation"]
        wheel, actual = 0, []
        for msg in mido.MidiFile(mid):
            if msg.type == "pitchwheel":
                wheel = msg.pitch
            elif msg.type == "note_on" and msg.velocity:
                actual.append(440 * 2 ** ((msg.note - 69 + wheel / 4096) / 12))
        for hz, row in zip(actual, events, strict=True):
            error = abs(1200 * np.log2(hz / row["baseHz"]))
            self.assertLessEqual(error, report["centsPerStep"] / 2 + 1e-9)
