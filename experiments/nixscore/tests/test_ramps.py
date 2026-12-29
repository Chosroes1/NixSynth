"""Linear BPM integration, inverse clocks, automation and real render paths."""
from fractions import Fraction
import math
import json
from pathlib import Path
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from blocks import BlockRenderer
from evaluate import ROOT, evaluate
from midi_export import PPQ, RAMP_ERROR_US, UnrepresentableMarker, write_midi
from mixgraph import Automation
from pluck import RATE, bounds, frame
from production import INPUT_GAIN, Mixdown, render_project
from project import Project, TimelineError, select
from stems import StemCache, project_tracks
from tempo_map import TempoMap, rational
from test_automation import point
from test_project import command
from test_timeline import point as speed
from timeline import MarkerReview, parse_patch


STUDY = ROOT/"examples/timeline/curves.nix"


def clock(axis, a=120, b=60):
    return TempoMap([dict(speed(0, a), ramp=axis), speed(4, b)])


class RampTests(unittest.TestCase):
    def test_integrals_and_inverses(self):
        for a, b in [(120, 60), (60, 120)]:
            by_q, by_time = clock("q", a, b), clock("seconds", a, b)
            self.assertAlmostEqual(float(by_q.times[1]), 4*math.log(2), places=11)
            self.assertEqual(by_time.times[1], Fraction(8, 3))
            self.assertNotEqual(by_q.seconds(2), by_time.seconds(2))
            # Sample by elapsed time, independent of either score-position query.
            for n in range(101):
                u = Fraction(n, 100)
                t = 4*math.log(2)*float(u)
                x = 4*a*((b/a)**float(u)-1)/(b-a)
                self.assertAlmostEqual(float(by_q.position(t)), x, places=10)
                self.assertAlmostEqual(float(by_q.seconds(Fraction(x))), t, places=10)
                t = u * Fraction(8, 3)
                x = (a + u*(b-a)/2)*t/60
                self.assertAlmostEqual(float(by_time.position(t)), float(x), places=10)
                self.assertAlmostEqual(float(by_time.seconds(x)), float(t), places=10)

    def test_nix_and_python_frames(self):
        data = evaluate("tests/ramps.nix")
        for case in data["data"]:
            c = TempoMap(case["speeds"])
            prev = -1
            for probe in case["rows"]:
                q, sec, sampled = map(rational, (probe["at"], probe["seconds"], probe["sampled"]))
                self.assertGreater(sec, prev)
                prev = sec
                self.assertLess(abs(c.seconds(q)-sec), Fraction(1, 10**10))
                self.assertEqual(frame(q, c), probe["frame"])
                self.assertLessEqual(abs(c.seconds(q)*RATE-probe["frame"]), Fraction(1, 2))
                self.assertLess(abs(c.seconds(sampled)*RATE-probe["frame"]), 1e-5)
                self.assertLess(abs(c.position(sec)-q), 1e-9)
                for rate in (44100, 48000, 96000):
                    index = round(sec * rate)
                    self.assertEqual(round(rate*c.seconds(c.position(Fraction(index, rate)))), index)

    def test_boundaries_and_flat_segments(self):
        c = Project(STUDY).clock
        for q, sec in zip(c.positions, c.times, strict=True):
            self.assertEqual(c.position(sec), q)
            self.assertEqual(c.seconds(q), sec)
            for n in (-1, 0, 1):
                i = round(sec*RATE) + n
                if i >= 0:
                    self.assertEqual(frame(c.position(Fraction(i, RATE)), c), i)
        plain = TempoMap([speed(0, 104), speed(4, 104)])
        for axis in ("q", "seconds"):
            flat = clock(axis, 104, 104)
            self.assertEqual(flat, plain)
            self.assertEqual(flat.key(), plain.key())
            self.assertEqual(flat.seconds(13), Fraction(15, 2))
            self.assertEqual(flat.position(flat.seconds(Fraction(8, 7))), Fraction(8, 7))
        self.assertNotEqual(clock("q").key(), clock("seconds").key())
        for speeds in ([dict(speed(0, 120), ramp="seconds")],
                       [dict(speed(0, 120), ramp="other"), speed(4, 60)]):
            with self.assertRaises(ValueError):
                TempoMap(speeds)

    def test_marker_edit_and_repair(self):
        p = Project(STUDY)
        with self.assertRaisesRegex(TimelineError, "missing-ramp-end"):
            p.revise({"tempos": {"land": None}})
        patch = parse_patch(p, "tempo", "110 at bar 2 beat 4 as fall")
        self.assertEqual(patch["tempos"]["fall"]["ramp"], "q")
        moved = p.revise(patch)
        cut = parse_patch(moved, "meter", "3/4 at bar 2")
        with self.assertRaisesRegex(TimelineError, "missing-beat") as caught:
            moved.revise(cut)
        repaired = MarkerReview(moved, [], cut, caught.exception.issues).repair({"tempos": {"fall": "group"}})
        self.assertEqual(repaired.clock.ramps[1].axis, "q")
        self.assertEqual(repaired.clock.positions[1], 6)

    def test_anchors_and_interpolation_are_independent(self):
        c = clock("seconds")
        # The two endpoints are exactly representable as both q and frame.
        for anchor, end in (("q", (4, 1)), ("seconds", (8, 3))):
            for axis, middle in (("q", Fraction(7, 12)), ("seconds", Fraction(1, 2))):
                lane = Automation("gain", dict(anchor=anchor, interpolate=axis, mode="linear",
                    points=[point(0, 1, 0), point(*end, 1)]), c)
                self.assertEqual(lane.frames.tolist(), [0, 117600])
                self.assertAlmostEqual(lane.samples(58800, 1).item(), float(middle), places=6)
                self.assertEqual(lane.samples(117600, 2).tolist(), [[1], [1]])
        mixed = dict(mode="hold", points=[point(1, 1, .5), dict(point(1, 1, 1), anchor="seconds")])
        for bpm in (120, c):
            lane = Automation("gain", mixed, bpm)
            self.assertEqual(lane.frames[0], frame(Fraction(1), bpm))
            self.assertEqual(lane.samples(44099, 2).tolist(), [[.5], [1]])
        for bad in (dict(mixed, anchor="bars"), dict(mixed, interpolate="linear"),
                    dict(mixed, points=[dict(point(0, 1, 0), anchor="beat")]),
                    dict(mixed, points=[point(2, 1, 0), mixed["points"][1]])):
            with self.assertRaises(ValueError):
                Automation("gain", bad, 120)

    def test_interpolation_crosses_a_step(self):
        c = TempoMap([speed(0, 120), speed(2, 60)])
        lane = dict(mode="linear", points=[point(0, 1, 0), point(4, 1, 1)])
        old = Automation("level", lane, c)
        new = Automation("level", dict(lane, interpolate="q"), c)
        self.assertAlmostEqual(old.samples(RATE, 1).item(), 1/3)
        self.assertEqual(new.samples(RATE, 1).item(), .5)
        self.assertEqual(new.samples(0, 0).shape, (0, 1))

    def test_cross_segment_note_blocks_seek_and_cache(self):
        p = Project(STUDY)
        note = select(p.original["events"], "bells/b/water/glint")["effective"]
        on, off, stop = bounds(note, p.clock)
        self.assertEqual((on, off), (frame(Fraction(6), p.clock), frame(Fraction(9), p.clock)))
        self.assertEqual(stop-off, round(.3*RATE))
        cache = StemCache()
        mix = Mixdown(p.mix, 997)
        changed = p.revise({"tempos": {"fall": dict(position=dict(bar=2), bpm=120, ramp="seconds")}})
        self.assertNotEqual(p.clock.key(), changed.clock.key())
        for take in (p, changed, p):
            result, names = project_tracks(take.original)
            stems = cache.prepare(result, take.clock, names)
            mix.graph = take.mix
            cached = mix.update(result, take.clock, names, stems)
            self.assertFalse(mix.report["reused"])
            self.assertIs(cached, mix.update(result, take.clock, names, stems))
            stream = BlockRenderer(result, take.clock, names, gain=INPUT_GAIN, mix=take.mix)
            expected = np.concatenate(list(stream.blocks(4096)))
            np.testing.assert_array_equal(cached, expected)
            a, b = on+37, off+79
            np.testing.assert_array_equal(np.concatenate(list(stream.blocks(127, a, b))), expected[a:b])
            np.testing.assert_array_equal(take.mix.from_stems(stems, INPUT_GAIN, a, b), expected[a:b])
            knots = take.mix.lanes["colour"].frames.tolist()
            self.assertEqual(knots, [0, 3*RATE, 6*RATE])

    def test_midi_ramp_readback_and_independent_tick_times(self):
        p = Project(STUDY)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"curves.mid"
            report = command(STUDY, "midi", path)
            midi = mido.MidiFile(path)
        approx = report["approximation"]
        self.assertEqual(midi.ticks_per_beat, PPQ)
        self.assertIn("continuous tempo curve", report["omitted"])
        tick, tempos = 0, {}
        for msg in midi.tracks[0]:
            tick += msg.time
            if msg.type == "set_tempo":
                self.assertNotIn(tick, tempos)
                tempos[tick] = msg.tempo
        self.assertEqual(tick, 12*PPQ)
        self.assertEqual(len(tempos), approx["steps"] + 2)
        self.assertTrue({0, 4*PPQ, 8*PPQ, 11*PPQ} <= tempos.keys())
        self.assertEqual(tempos, {row["tick"]:row["micros"] for row in report["tempos"]})
        # Integrate the re-parsed MIDI independently at every tick.
        elapsed, period, errors = 0, 500000, []
        for i in range(tick+1):
            errors.append(abs(elapsed/PPQ - float(p.clock.seconds(Fraction(i, PPQ)))*1e6))
            period = tempos.get(i, period)
            elapsed += period
        self.assertLessEqual(max(errors), approx["maxErrorUs"]+1e-6)
        self.assertLessEqual(approx["maxErrorUs"], RAMP_ERROR_US)
        tick = 0
        actual = []
        for msg in midi.tracks[1]:
            tick += msg.time
            if msg.type in ("note_on", "note_off"):
                actual.append((tick, msg.type, msg.note))
        expected = []
        for evt in p.original["events"]:
            n = evt["effective"]
            q = rational(n["at"])
            expected.extend([(q*PPQ, "note_on", n["pitch"]),
                             ((q+rational(n["duration"]))*PPQ, "note_off", n["pitch"])])
        self.assertEqual(sorted(actual), sorted(expected))
        events = [errors[i] for i, _, _ in actual] + [errors[-1]]
        self.assertAlmostEqual(max(events), approx["readbackMaxEventErrorUs"], places=6)

    def test_reject_coarse_ramp_without_writing(self):
        p = Project(STUDY)
        for den, reason in [(PPQ, "timing error"), (PPQ+1, "PPQ")]:
            take = p.revise({"tempos": {
                "start": dict(position=0, bpm=120, ramp="seconds"),
                "turn": dict(position=dict(num=1, den=den), bpm=30)}})
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"coarse.mid"
                with self.assertRaisesRegex(UnrepresentableMarker, reason):
                    write_midi(take.resolve([]), path)
                self.assertFalse(path.exists())

    def test_cli_conflicts_reopen_and_retained_gesture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            draft, repair = root/"draft.json", root/"repair.json"
            source = root/"source.nix"
            source.write_text(f"import {STUDY}")
            origin = command(source, "timeline", "--cursor", "9")
            self.assertAlmostEqual(origin["cursorBpm"], math.sqrt(7200))
            draft.write_text(json.dumps({"tempos": {"land": None}}))
            fixed = root/"fixed.json"
            args = source, "timeline", "--draft", draft, "--cursor", "9", "--save", fixed
            issue, = command(*args, status=1)["issues"]
            self.assertEqual(set(issue["options"]), {"step"})
            self.assertFalse(fixed.exists())
            repair.write_text(json.dumps({"tempos": {"rise": "step"}}))
            result = command(*args, "--repair", repair)
            self.assertEqual(result["after"]["cursorBpm"], 60)
            self.assertEqual(command(source, "--session", fixed, "check")["markerChanges"], 2)
            # Change the source underneath an existing curve edit. Repair
            # keeps the selected time domain and the independent note edit.
            edited, saved = root/"edited.json", root/"saved.json"
            target = "bells/b/water/glint"
            command(source, "gesture", target, "lock=1/2", "--keep-steps", "--save", edited)
            draft.write_text(json.dumps({"tempos": {"fall":
                dict(position=dict(bar=2), bpm=120, ramp="seconds")}}))
            command(source, "--session", edited, "timeline", "--draft", draft, "--save", saved)
            prior = saved.read_bytes()
            source.write_text(f"""args: let p = import {STUDY} args; in p // {{
              timeline = p.timeline // {{ tempos = p.timeline.tempos // {{
                fall = p.timeline.tempos.fall // {{ bpm = 116; }};
              }}; }};
            }}""")
            args = source, "--session", saved, "timeline"
            conflict, = command(*args, status=1)["issues"]
            self.assertEqual(conflict["code"], "changed-marker")
            self.assertEqual(conflict["after"]["ramp"], "seconds")
            repair.write_text(json.dumps({"tempos": {"fall": "reapply"}}))
            destination = root/"restored.json"
            command(*args, "--repair", repair, "--save", destination)
            self.assertEqual(saved.read_bytes(), prior)
            p, layer = Project.open_session(source, destination)
            self.assertEqual(p.clock.ramps[1].axis, "seconds")
            note = select(p.resolve(layer)["after"]["events"], target)["effective"]
            on, off, stop = bounds(note, p.clock)
            self.assertEqual(on, frame(Fraction(13, 2), p.clock))
            self.assertEqual(off, frame(Fraction(9), p.clock))
            self.assertEqual(stop-off, round(.3*RATE))

    def test_wav_roundtrip(self):
        p = Project(STUDY)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"curves.wav"
            command(STUDY, "render", path)
            wav, rate = sf.read(path)
            self.assertEqual(rate, RATE)
            self.assertEqual(len(wav), 320721)
            self.assertTrue(np.isfinite(wav).all())
            self.assertTrue(0 < abs(wav).max() < 1)
            np.testing.assert_allclose(wav, render_project(p.original, p.clock, p.mix), atol=2**-22, rtol=0)
