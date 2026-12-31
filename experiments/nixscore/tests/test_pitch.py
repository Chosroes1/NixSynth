"""Pitch study across Nix, sessions, actual PCM and channel bend messages."""
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from evaluate import ROOT
from gestures import gesture
from midi_export import write_midi
from pitch_motion import amend_pitch, motion, oscillator
from pluck import RATE, plan, render_pair, synthesize
from production import Mixdown, render_project
from project import Project, binding, repair, select
from stems import StemCache, project_tracks
from test_project import command
from test_timeline import point
from test_tuning import EQUAL, PURE, THIRD

SOURCE = ROOT / "examples/tuning/motion.nix"
FIRST = "lead/arc/rise"


def measured(audio, start):
    """Interpolate consecutive rising crossings and estimate cycle-midpoint Hz."""
    x = audio[start*RATE:(start+2)*RATE, 0]
    i = np.flatnonzero((x[:-1] < 0) & (x[1:] >= 0))
    t = (i - x[i]/(x[i+1]-x[i])) / RATE
    # Exclude the preceding key’s 0.2 s release.
    t = t[(t > .22) & (t < 1.95)]
    return (t[1:]+t[:-1])/2, 1/np.diff(t)


class PitchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.p = Project(SOURCE)
        self.event = select(self.p.original["events"], FIRST)

    def test_cli_follow_and_exact(self):
        for assignment, expected in [("cents=25", 550*2**(25/1200)), ("hz=432", 432)]:
            path = self.out / assignment
            command(EQUAL, "pitch", THIRD, assignment, "glide=50", "--save", path)
            self.assertEqual(json.loads(path.read_text())["format"], "nixscore-pitch-study-1")
            row = command(PURE, "--session", path, "trace", THIRD)
            self.assertEqual(row["inherited"]["frequencyHz"], 550)
            self.assertAlmostEqual(row["effective"]["frequencyHz"], expected)
            self.assertEqual(motion(row["effective"])["points"][-1], [1, 50])
        for mode, code in [("exact", "changed-snapshot"), ("follow", "changed-scale")]:
            path = self.out / mode
            command(EQUAL, "pitch", THIRD, "degrees=1", "--mode", mode, "--save", path)
            args = PURE, "--session", path
            row, = command(*args, "review", status=1)
            self.assertEqual(row["code"], code)
            self.assertIsNone(row["effective"])
            command(*args, "midi", self.out / "blocked", "--bend", status=1)
            self.assertFalse((self.out / "blocked").exists())
            dest = self.out / (mode+"-fixed")
            command(*args, "retarget", THIRD, THIRD, "--save", dest)
            self.assertEqual(command(PURE, "--session", dest, "trace", THIRD)["effective"]["frequencyHz"], 660)

    def test_combined_replay_and_reset(self):
        path = self.out / "layer"
        source = ROOT / "examples/timeline/project.nix"
        p = Project(source).revise({"meters":{"turn":{"bar":2, "denominator":4, "groups":[1,1,1]}}})
        target = "bells/b/water/glint"
        e = select(p.original["events"], target)
        edit = amend_pitch(e, ["cents=-17", "bend=0:0,0.7:40,1:5", "vib=6,12"])
        edit["gestures"] = [gesture("shift", Fraction(1, 12))]
        old = binding(e, edit)
        old["transform"] = dict(name="soften", version=1)
        p.save(path, [old])
        q, layer = Project.open_session(source, path)
        self.assertEqual((q.timing, layer), (p.timing, [old]))
        result = q.resolve(layer)["after"]
        self.assertFalse(result["issues"])
        effective = select(result["events"], target)
        self.assertEqual(len(effective["gestureReport"]["steps"]), 1)
        self.assertAlmostEqual(effective["effective"]["pitch"], e["inherited"]["pitch"]-.17)
        reset = amend_pitch(effective, ["anchor=inherit", "motion=inherit"])
        self.assertEqual(reset, dict(ref=e["ref"], gestures=edit["gestures"]))
        data = json.loads(path.read_text())
        data["format"] = "nixscore-timeline-1"
        path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            Project.open_session(source, path)

    def test_invalid_and_out_of_range_replay(self):
        for text in ("hz=nan", "degrees=1.5", "cents=inf", "glide=20 bend=0:0,1:0",
                     "bend=0:0,0:1,1:1", "bend=0:0,0.8:5", "vib=-4,2", "vib=5,0",
                     "cents=1 hz=432", "vib=4,12 motion=inherit", "motion=foo"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                amend_pitch(self.event, text.split())
        e = self.event
        old = binding(e, amend_pitch(e, ["glide=300"]))
        path = self.out / "high.nix"
        path.write_text(SOURCE.read_text().replace("hz 440", "hz 12000").replace(
            'tone "turn" 2', 'tone "turn" 0').replace("[ 1 100 ]", "[ 1 0 ]"))
        high = Project(path)
        result = high.resolve([old])
        self.assertEqual(result["checks"][0]["code"], "unplayable-edit")
        row = select(result["after"]["events"], FIRST)
        self.assertEqual(row["inherited"], row["effective"])
        self.assertFalse(high.resolve(repair([old], 0))["after"]["issues"])
        path.write_text(SOURCE.read_text().replace('occurrence "solo"', 'occurrence "other"'))
        self.assertEqual(Project(path).resolve([old])["checks"][0]["code"], "reused-path")

    def test_wav_frequency_and_phase(self):
        path = self.out / "arc.wav"
        report = command(SOURCE, "render", path)
        audio, rate = sf.read(path)
        self.assertEqual((rate, audio.shape), (RATE, (361620, 2)))
        self.assertTrue(np.isfinite(audio).all() and 0 < report["peak"] < 1)
        for start, curve in [(0, lambda t: 50*t),
                             (2, lambda t: 50+50*abs(t-1)),
                             (4, lambda t: 50+18*np.sin(10*np.pi*t))]:
            t, hz = measured(audio, start)
            self.assertGreater(len(t), 750)
            self.assertLess(np.max(abs(1200*np.log2(hz/440)-curve(t))), .08)
        voices, _ = plan(self.p.original, self.p.clock)
        turn = next(v for v in voices if v and v.ref["event"] == "turn")
        gate, size = turn.off-turn.start, turn.end-turn.start
        cycles, _ = oscillator(turn.note, gate, size, RATE)
        t = np.arange(size-1) / RATE
        expected = 440 * np.exp2((50+50*abs(np.minimum(t, 2)-1))/1200)
        np.testing.assert_allclose(np.diff(cycles)*RATE, expected, rtol=0, atol=1e-8)
        # The oscillator itself must survive the corner and release without a reset.
        audio = turn.sound()[:, 0]
        keep = (t > .15) & (t < 2.08)
        self.assertTrue(np.all(np.signbit(audio[:-1][keep]) == np.signbit(np.sin(2*np.pi*cycles[:-1][keep]))))

    def test_zero_glide_preserves_kick_phase(self):
        path = self.out / "kick.nix"
        path.write_text("""{ lib }: lib.project {
          id = "kick"; title = "Kick"; bpm = 120;
          tracks.main = {
            instrument = lib.instrument "kick" { pick = 0.15; decay = 0.25; };
            score = lib.line "test" [ (lib.note "a" 48 1) ];
          };
        }""")
        session = self.out / "zero.json"
        command(path, "pitch", "main/test/a", "glide=0", "--save", session)
        original = command(path, "render", self.out / "a.wav")
        edited = command(path, "--session", session, "render", self.out / "b.wav")
        self.assertEqual(edited["sha256"], original["sha256"])

    def test_engines_and_cache(self):
        note = self.event["effective"]
        for engine in ("table", "kick", "snare", "hat", "reed", "pluck", "graph"):
            params = dict(note["params"])
            if engine not in ("reed", "pluck"):
                del params["harmonics"]
            if engine == "graph":
                params["graph"] = dict(nodes=[dict(id="x", op="triangle", ratio=1)], outputs=["x"]*3)
            if engine == "table":
                params["cycle"] = [0, .6, 1, .6, 0, -.6, -1, -.6]
            n = dict(note, params=params, engine=engine)
            a = synthesize(n, self.event["ref"], 4410, 9000)
            del n["pitchMotion"]
            b = synthesize(n, self.event["ref"], 4410, 9000)
            self.assertTrue(np.isfinite(a).all() and not np.array_equal(a, b), engine)
        cache = StemCache()
        mix = Mixdown(self.p.mix, 997)
        old = self.p.original
        e = select(old["events"], "lead/arc/turn")
        study = self.p.resolve([binding(e, amend_pitch(e, ["vib=5,12"]))])
        a, b, reused = render_pair(study)
        self.assertEqual(reused, 4)
        self.assertTrue(np.any(a != b))
        for take in (old, study["after"], old):
            result, names = project_tracks(take)
            stems = cache.prepare(result, self.p.clock, names)
            audio = mix.update(result, self.p.clock, names, stems)
            np.testing.assert_array_equal(audio, render_project(result, self.p.clock, self.p.mix))
            if take is not old:
                rows = cache.report["current"]["tracks"]
                self.assertEqual(rows["reference"]["action"], "reused")
                self.assertEqual(rows["lead"]["reasons"], ["pitch"])
                self.assertEqual(rows["lead"]["window"], (2*RATE, round(4.2*RATE)))

    def test_midi_readback(self):
        path = self.out / "arc.mid"
        self.assertIn("pitch motion", command(SOURCE, "midi", path, status=2))
        self.assertFalse(path.exists())
        report = command(SOURCE, "midi", path, "--bend")["bendApproximation"]
        self.assertEqual(report["samples"], 3840)
        self.assertLess(max(x["maxQuantizationCents"] for x in report["notes"]), 200/16384)
        self.assertLess(max(x["maxHoldAndQuantizationCents"] for x in report["notes"]), 1.2)
        midi = mido.MidiFile(path)
        track = midi.tracks[1]
        self.assertEqual([(m.control, m.value) for m in track if m.type == "control_change"],
                         [(101,0),(100,0),(6,2),(38,0),(101,127),(100,127)])
        tick = 0
        active = wheel = None
        sequence, targets = [], []
        for msg in track:
            tick += msg.time
            if tick == 960:
                sequence.append(msg.type)
            if msg.type == "pitchwheel":
                wheel = msg.pitch
            if msg.type == "note_off":
                active = None
            if msg.type == "note_on":
                active = msg.note
            if active is not None and tick < 960:
                targets.append((tick, (active-69)*100 + wheel*200/8192))
        self.assertEqual(sequence, ["note_off", "pitchwheel", "pitchwheel", "note_on"])
        self.assertEqual(wheel, 0)
        self.assertEqual(len(targets), 960)
        self.assertLess(max(abs(c-100*t/960) for t, c in targets), .01221)
        self.assertFalse(any(m.type == "pitchwheel" for m in midi.tracks[2]))

    def test_nonuniform_tick_spacing(self):
        path = self.out / "tempo.mid"
        study = self.p.resolve([])
        study["timeline"] = dict(speeds=[point(0, 120), point(1, 60)],
                                 signatures=[dict(at=0, numerator=4, denominator=4)])
        write_midi(study, path, bend=True)
        tick = 0
        for msg in mido.MidiFile(path).tracks[1]:
            tick += msg.time
            if msg.type == "note_on":
                key = msg.note
            if tick == 480 and msg.type == "pitchwheel":
                # One beat of two has elapsed, but only 0.5 s of a 1.5 s gate.
                self.assertAlmostEqual((key-69)*100 + msg.pitch*200/8192, 100/3, delta=.01221)
                return
        self.fail("Missing bend at tempo change")

    def test_bend_limits_and_static_tuning(self):
        path = self.out / "study.mid"
        study = self.p.resolve([])
        bad = deepcopy(study)
        e = select(bad["after"]["events"], FIRST)
        bad["after"]["events"].append(dict(e, ref=dict(e["ref"], event="other")))
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            write_midi(bad, path, bend=True)
        wide = self.p.resolve([binding(self.event, amend_pitch(self.event, ["glide=480"]))])
        with self.assertRaisesRegex(ValueError, "bend range"):
            write_midi(wide, path, bend=True)
        with self.assertRaisesRegex(ValueError, "percussion channel"):
            write_midi(dict(study, tracks=[str(i) for i in range(9)]+study["tracks"]), path, bend=True)
        self.assertFalse(path.exists())
        report = write_midi(Project(PURE).resolve([]), path, bend=True)["bendApproximation"]
        self.assertEqual(report["samples"], 9)
        self.assertGreater(max(row["maxQuantizationCents"] for row in report["notes"]), .001)
