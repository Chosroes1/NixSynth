"""After Rain, an original expression study by ChatGPT (Codex)."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import json
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from evaluate import ROOT
from expression import amend_gain, exact, phrasing
from midi_export import write_midi
from pitch_motion import oscillator
from pluck import RATE, frame, plan, render, render_pair, synthesize
from production import Mixdown, render_project
from project import Project, binding, select
from stems import StemCache, project_tracks
from tempo_map import TempoMap, rational
from test_timeline import point
from test_project import command

SOURCE = ROOT / "examples/touch/project.nix"
FIRST = "keys/drops/left"
MIDDLE = "wind/air/crest"


def voices(result, clock):
    return {v.ref["event"]: v for v in plan(result, clock)[0] if v}


class ExpressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project(SOURCE)
        cls.plain = Project(SOURCE.with_name("plain.nix"))
        cls.pedal = Project(SOURCE.with_name("pedal.nix"))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.clock = self.p.clock
        self.take = deepcopy(self.p.original)
        self.events = self.take["events"]

    def test_gain_session_and_combined_reload(self):
        session = self.out / "level.json"
        command(SOURCE, "edit", FIRST, "--gain-curve", "0:0,0.5:1,1:0.3", "--save", session)
        self.assertEqual(json.loads(session.read_text())["format"], "nixscore-touch-study-1")
        pitch = self.out / "pitch.json"
        command(SOURCE, "--session", session, "pitch", FIRST, "glide=75", "--save", pitch)
        timed = self.out / "timed.json"
        command(SOURCE, "--session", pitch, "gesture", FIRST, "gate=3/2", "--keep-steps", "--save", timed)
        row = command(SOURCE, "--session", timed, "trace", FIRST)
        self.assertEqual(rational(row["playing"]["keyOff"]), 6.75)
        self.assertEqual(rational(row["playing"]["pedalUp"]), 9.5)
        self.assertEqual(row["effective"]["touch"]["gain"], [[0,0],[.5,1],[1,.3]])
        self.assertEqual(row["effective"]["pitchMotion"]["points"][-1], [1,75])
        reset = self.out / "reset.json"
        command(SOURCE, "--session", timed, "edit", FIRST, "--gain-curve", "inherit", "--save", reset)
        self.assertEqual(json.loads(reset.read_text())["format"], "nixscore-pitch-study-1")
        self.assertIsNone(command(SOURCE, "--session", reset, "trace", FIRST)["effective"]["touch"]["gain"])
        for bad in ["0:0,1:nan", "0:0,1:2", "0:0,0:1,1:0", "0:0,0.5:1"]:
            with self.assertRaises(ValueError):
                amend_gain({}, bad)
        data = json.loads(session.read_text())
        data["format"] = "nixscore-review-1"
        session.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            Project.open_session(SOURCE, session)

    def test_overrides_and_exact_binding(self):
        e = select(self.events, "wind/air/rise")
        change = binding(e, amend_gain({}, "off"))
        result = self.p.resolve([change])
        self.assertIsNone(select(result["after"]["events"], "wind/air/rise")["effective"]["touch"]["gain"])
        self.assertEqual(render_pair(result)[2], 6)
        changed = self.plain.resolve([dict(change, mode="exact")])
        self.assertEqual(changed["checks"][0]["code"], "changed-snapshot")
        study = self.p.resolve([binding(select(self.events, MIDDLE), amend_gain({}, "0:0,1:0"))])
        self.assertFalse(voices(study["after"], self.clock)["last"].joined)

    def test_boundaries_and_wav(self):
        row = command(SOURCE, "trace", FIRST)["playing"]
        self.assertEqual([rational(row[k]) for k in ("scoreOff", "keyOff", "pedalUp", "releaseAt")],
                         [7, 6.5, 9.5, 9.5])
        self.assertEqual(row["frames"], dict(start=242550, keyOff=264600, releaseAt=396900, end=411012))
        self.assertEqual(next(e for e in command(SOURCE, "inspect")["events"]
                              if e["target"] == FIRST)["playing"], row)
        for p, frames in [(self.plain, 374850), (self.p, 411012)]:
            path = self.out / (p.path.stem + ".wav")
            report = command(p.path, "render", path)
            audio, rate = sf.read(path)
            self.assertEqual((rate, audio.shape), (RATE, (frames, 2)))
            self.assertTrue(np.isfinite(audio).all() and 0 < report["peak"] < 1)
            np.testing.assert_allclose(audio, render_project(p.original, p.clock, p.mix), atol=2**-23, rtol=0)
            self.assertEqual(bool(np.any(audio[-4000:])), p is self.p)

    def test_cross_tempo_gain_pitch_and_frozen_tail(self):
        # 120 -> 60 at q=1. The halfway gain peak falls at q=5/4.
        n = select(self.events, "wind/air/rise")["effective"]
        n["sustainPedal"] = dict(_type="nixscore-pedal-1", spans=[[1, 3]])
        v = voices(self.take, self.clock)["rise"]
        self.assertEqual((v.off, v.release), (66150, 110250))
        x = np.arange(v.end)
        expected = np.interp(x, [0, 33075, 66150], [.1, 1., .35])
        n["touch"]["gain"] = None
        unscaled = voices(self.take, self.clock)["rise"].sound()
        n["touch"]["gain"] = [[0, .1], [.5, 1], [1, .35]]
        np.testing.assert_allclose(v.sound(), unscaled*expected[:, None], atol=1e-14, rtol=0)
        cycles, _ = oscillator(v.note, v.off, v.end, RATE)
        cents = -50 + 50*np.minimum(1, x[:-1]/66150)
        np.testing.assert_allclose(np.diff(cycles)*RATE, 440*np.exp2(cents/1200), atol=1e-8, rtol=0)
        self.assertGreater(np.max(abs(v.sound()[v.release-1000:v.release])), .001)

    def test_ramp_does_not_stretch_release(self):
        n = select(self.events, FIRST)["effective"]
        n["touch"]["hold"] = exact(Fraction(3,2))
        for axis in ("q", "seconds"):
            clock = TempoMap([dict(point(0,120), ramp=axis), point(7,60)])
            v = voices(self.take, clock)["left"]
            self.assertEqual((v.start, v.off, v.release),
                             tuple(frame(Fraction(q), clock) for q in (6,7.5,9.5)))
            self.assertEqual(v.end-v.release, 14112)

    def test_all_engines_apply_gain_after_normalization(self):
        e = select(self.events, "wind/air/rise")
        for engine in ("pluck", "reed", "kick", "snare", "hat", "graph", "table"):
            note = deepcopy(e["effective"])
            note["engine"] = engine
            params = note["params"]
            if engine not in ("pluck", "reed"):
                del params["harmonics"]
            if engine == "graph":
                params["graph"] = dict(nodes=[dict(id="x", op="triangle", ratio=1),
                                             dict(id="y", op="envelope", input="x")], outputs=["y"]*3)
            if engine == "table":
                params["cycle"] = [0, .5, 1, .5, 0, -.5, -1, -.5]
            note["touch"]["gain"] = [[0,.5], [1,.5]]
            a = synthesize(note, e["ref"], 4410, 15876, sustain=4410)
            del note["touch"]
            b = synthesize(note, e["ref"], 4410, 15876, sustain=4410)
            self.assertTrue(np.isfinite(a).all() and np.any(a))
            np.testing.assert_array_equal(a, b*.5)

    def test_pedal_boundaries_and_retrigger(self):
        held = voices(self.take, self.clock)
        dry = voices(self.plain.original, self.clock)["left"]
        first, again = held["left"], held["again"]
        self.assertEqual(first.note["pitch"], again.note["pitch"])
        self.assertTrue(first.off < again.start < first.release == again.release)
        self.assertEqual(first.end, again.end)
        np.testing.assert_array_equal(first.sound()[:first.off-first.start], dry.sound()[:dry.off-dry.start])
        self.assertGreater(np.max(abs(first.sound()[again.start-first.start:])), .01)
        for event in self.events:
            n = event["effective"]
            if n["track"] == "keys":
                n["sustainPedal"]["spans"] = [[exact(Fraction(13,2)), exact(Fraction(15,2))], [8, 9]]
        rows = voices(self.take, self.clock)
        self.assertEqual(rows["left"].release, rows["right"].off)
        self.assertEqual(rows["right"].sustain, 0)
        self.assertEqual(rows["again"].sustain, RATE//2)

    def test_legato_contacts_silence_and_unisons(self):
        a, b = voices(self.take, self.clock), voices(self.plain.original, self.clock)
        self.assertEqual(a["first"].off - a["crest"].start, RATE//12)
        self.assertLess(np.linalg.norm(a["crest"].sound()[:300]),
                        .1*np.linalg.norm(b["crest"].sound()[:300]))
        middle = select(self.events, MIDDLE)
        # An explicit lane never guesses between simultaneous events.
        twin = dict(middle, ref=dict(middle["ref"], event="other"))
        for extra in ([twin], [dict(twin, effective=dict(twin["effective"], pitch=70))]):
            rows = phrasing(list(reversed(self.events + extra)))
            self.assertFalse(any("legatoFrom" in row for row in rows))
        middle["muted"] = True
        self.assertFalse(voices(self.take, self.clock)["last"].joined)
        middle["muted"] = False
        middle["effective"]["velocity"] = 0
        self.assertFalse(voices(self.take, self.clock)["last"].joined)

    def test_timing_step_breaks_link_and_cache_rebuilds(self):
        e = select(self.events, MIDDLE)
        study = self.p.resolve([binding(e, dict(shift=exact(Fraction(1,12))))])
        after = study["after"]
        self.assertNotIn("legatoFrom", select(after["events"], MIDDLE)["playing"])
        self.assertIn("legatoTo", select(after["events"], MIDDLE)["playing"])
        self.assertNotIn("legatoTo", select(after["events"], "wind/air/first")["playing"])
        a, b, reused = render_pair(study)
        self.assertEqual(reused, 5)
        np.testing.assert_array_equal(a, render(self.take, self.clock))
        np.testing.assert_array_equal(b, render(after, self.clock))
        self.assertTrue(np.any(a != b))

    def test_cache_dependencies_and_rollback(self):
        cache, mix = StemCache(), Mixdown(self.p.mix, 997)
        def check(take, changed=None, reason=None):
            ordered, names = project_tracks(take)
            stems = cache.prepare(ordered, self.clock, names)
            current = mix.update(ordered, self.clock, names, stems)
            np.testing.assert_array_equal(current, render_project(ordered, self.clock, self.p.mix))
            if changed:
                rows = cache.report["current"]["tracks"]
                self.assertIn(reason, rows[changed]["reasons"])
                self.assertEqual(rows["keys" if changed == "wind" else "wind"]["action"], "reused")
            return current
        start = check(self.take)
        select(self.events, "wind/air/rise")["effective"]["touch"]["gain"][0][1] = .3
        check(self.take, "wind", "gain")
        select(self.events, MIDDLE)["effective"]["touch"]["legato"] = None
        check(self.take, "wind", "legato")
        # Key-up changes under a pedal even though release and end stay fixed.
        select(self.events, FIRST)["effective"]["touch"]["hold"] = exact(Fraction(1, 3))
        check(self.take, "keys", "gate")
        for item in self.events:
            if item["effective"]["track"] == "keys":
                item["effective"]["sustainPedal"]["spans"] = [[6, 9]]
        check(self.take, "keys", "sustain")
        self.assertEqual(cache.report["current"]["tracks"]["keys"]["window"], (242550, 411012))
        np.testing.assert_array_equal(check(self.p.original), start)

    def test_midi_readback_and_order(self):
        path = self.out / "pedal.mid"
        report = command(self.pedal.path, "midi", path, "--bend")
        self.assertEqual(report["sustainCC64"]["keys"], [dict(tick=2880,value=127),dict(tick=4560,value=0)])
        def messages(path):
            tick = 0
            for m in mido.MidiFile(path).tracks[1]:
                tick += m.time
                if not m.is_meta:
                    self.assertEqual(m.channel, 0)
                    if m.type == "control_change":
                        self.assertEqual(m.control, 64)
                    yield tick, m.type, m.value if m.type == "control_change" else m.note
        self.assertEqual(list(messages(path)), [
            (2880,"control_change",127), (2880,"note_on",62), (3120,"note_off",62),
            (3360,"note_on",69), (3600,"note_off",69), (3840,"note_on",62),
            (4080,"note_off",62), (4560,"control_change",0)])
        take = deepcopy(self.pedal.resolve([]))
        for e in take["after"]["events"]:
            n = e["effective"]
            if n["track"] == "keys":
                n["pitch"] = 62
                n["touch"]["hold"] = 1
                n["sustainPedal"]["spans"] = [[7, 8]]
        other = self.out / "tie.mid"
        write_midi(take, other, bend=True)
        for tick in (3360,3840):
            self.assertEqual([m for t,m,_ in messages(other) if t == tick], ["control_change","note_off","note_on"])

    def test_diagnostics(self):
        path = self.out / "bad.mid"
        for kind in ("legato", "per-note gain", "retune sustained", "PPQ", "Overlapping"):
            study = deepcopy(self.pedal.resolve([]))
            n = select(study["after"]["events"], FIRST)["effective"]
            if kind == "legato":
                n["touch"]["legato"] = "hand"
            elif kind == "per-note gain":
                n["touch"]["gain"] = [[0,0], [1,1]]
            elif kind == "retune sustained":
                n["pitchMotion"] = select(self.events, "wind/air/rise")["effective"]["pitchMotion"]
            elif kind == "PPQ":
                n["touch"]["hold"] = exact(Fraction(1, 7))
            else:
                n["touch"]["hold"] = 3
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, kind):
                write_midi(study, path, bend=True)
            self.assertFalse(path.exists())

    def test_bad_inputs_and_duration_cap(self):
        for field, value in (("gain", [[0,1], [1, float("nan")]]), ("hold", 0), ("legato", [])):
            take = deepcopy(self.take)
            select(take["events"], FIRST)["effective"]["touch"][field] = value
            with self.assertRaises(ValueError):
                plan(take, self.clock)
        n = select(self.events, FIRST)["effective"]
        n["sustainPedal"]["spans"] = [[6, 61]]
        with self.assertRaisesRegex(ValueError, "60 s"):
            plan(self.take, self.clock)
