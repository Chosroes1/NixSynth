"""Repair named markers without losing note evidence or implicit grid dependencies."""
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from evaluate import ROOT
from midi_export import write_midi
from production import render_project
from project import Project, TimelineError, binding
from test_project import command
from timeline import MarkerReview, coordinate, markers, open_for_review, parse_patch
from workbench import write_mix

SONG = ROOT/"examples/timeline/project.nix"
TURN = dict(meters=dict(turn=dict(bar=2, denominator=4, groups=[1, 1, 1])))


class MarkerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.session = self.tmp/"session.json"
        self.save = self.tmp/"repaired.json"
        self.source = self.tmp/"song.nix"
        self.draft = self.write("draft", TURN)
        self.song = Project(SONG)

    def write(self, name, data):
        path = self.tmp/(name+".json")
        path.write_text(json.dumps(data))
        return path

    def test_fixed_group_next_and_second_meter_change(self):
        song = self.song.revise(parse_patch(self.song, "tempo", "60 at bar 2 beat 4 as slow"))
        song.save(self.session, [])
        args = SONG, "--session", self.session, "timeline", "--draft", self.draft, "--cursor", "8"
        report = command(*args, "--save", self.save, status=1)
        self.assertFalse(self.save.exists())
        issue, = report["issues"]
        self.assertEqual(issue["code"], "missing-beat")
        self.assertEqual(set(issue["options"]), {"fixed","group","next"})
        audio = {}
        for choice, pos, later in [("fixed",7,7), ("group",6,6), ("next",7,8)]:
            repair = self.write("choice", {"tempos":{"slow":choice}})
            dest = self.tmp/(choice+".json")
            report = command(*args, "--repair", repair, "--save", dest)
            self.assertEqual(report["issues"], [])
            reopened, _ = Project.open_session(SONG, dest)
            self.assertEqual(reopened.clock.positions[-1], pos)
            audio[choice] = render_project(reopened.original, reopened.clock, reopened.mix)
            study = reopened.resolve([])
            wav, midi = dest.with_suffix(".wav"), dest.with_suffix(".mid")
            write_mix(study, wav, reopened.mix)
            samples, rate = sf.read(wav)
            self.assertEqual(rate, 44100)
            np.testing.assert_allclose(samples, audio[choice], rtol=0, atol=2**-22)
            write_midi(study, midi)
            tick = 0
            speeds = []
            for message in mido.MidiFile(midi).tracks[0]:
                tick += message.time
                if message.type == "set_tempo":
                    speeds.append((tick, message.tempo))
            self.assertEqual(speeds, [(0, 500000), (pos*480, 1000000)])
            restored = reopened.revise(dict(meters=dict(turn=None)))
            self.assertEqual(restored.clock.positions[-1], later)
        np.testing.assert_array_equal(audio["fixed"], audio["next"])
        for extension in ("wav", "mid"):
            self.assertEqual((self.tmp/f"fixed.{extension}").read_bytes(),
                             (self.tmp/f"next.{extension}").read_bytes())
        self.assertEqual(len(audio["group"])-len(audio["fixed"]), 22050)

    def test_fractional_group_coordinate_roundtrip(self):
        p = Project(SONG.with_name("groups.nix"))
        rows = markers(p)["signatures"]
        patch = parse_patch(p, "tempo", "207/2 at bar 2 beat 3 offset 1/3 as off")
        t = p.revise(patch)
        q = t.clock.positions[-1]
        self.assertEqual(q, Fraction(35,6))
        self.assertEqual(coordinate(rows, q), patch["tempos"]["off"]["position"])
        self.assertEqual(parse_patch(t, "tempo", "95 at bar 2 beat 3 offset 1/3")["tempos"]["off"]["bpm"], 95)
        with self.assertRaisesRegex(TimelineError, "outside-beat"):
            p.revise(parse_patch(p, "tempo", "87 at bar 2 beat 1 offset 1"))

    def test_multiple_choices_collision_and_unknown_input(self):
        p = self.song.revise(dict(tempos=dict(
            a=dict(bpm=99, position=dict(bar=2, beat=4)),
            b=dict(bpm=77, position=dict(bar=2, beat=4, offset=dict(num=1,den=3))))))
        with self.assertRaises(TimelineError) as error:
            p.revise(TURN)
        review = MarkerReview(p, [], TURN, error.exception.issues)
        with self.assertRaisesRegex(TimelineError, "missing-beat"):
            review.repair(dict(tempos=dict(a="fixed")))
        with self.assertRaisesRegex(TimelineError, "duplicate-tempo"):
            review.repair(dict(tempos=dict(a="next", b="fixed")))
        with self.assertRaisesRegex(ValueError, "Unknown repair"):
            review.repair(dict(tempos=dict(a="discard", b="group")))
        with self.assertRaisesRegex(ValueError, "without a conflict"):
            review.repair(dict(tempos=dict(a="group", b="fixed", c="next")))
        # The inherited slow marker also moves to q=7. Choose the fractional
        # fixed position for b and the last group's start for a.
        fixed = review.repair(dict(tempos=dict(a="group", b="fixed")))
        self.assertEqual(fixed.clock.positions, (0, 6, 7, Fraction(22,3)))
        self.assertEqual(p.clock.positions, (0,7,Fraction(22,3),8))

    def change_source(self, name="slow", bpm=80):
        self.source.write_text(f"""args: let p = import {SONG} args; in p // {{
          timeline = p.timeline // {{ tempos = {{
            inherit (p.timeline.tempos) start;
            {name} = {{ position = 8; bpm = {bpm}; }};
          }}; }};
        }}""")

    def test_stale_session_discard_reapply_and_retarget(self):
        song = self.song.revise(parse_patch(self.song, "tempo", "90 at bar 3 as slow"))
        layer = [binding(song.original["events"][0], {"transpose":2}, "exact")]
        song.save(self.session, layer)
        before = self.session.read_bytes()
        args = self.source, "--session", self.session, "timeline"
        for choice, name, bpm in [("discard","slow",80), ("reapply","slow",90), ("target bridge","bridge",90)]:
            self.change_source(name)
            report = command(*args, status=1)
            issue, = report["issues"]
            self.assertEqual(issue["expected"]["bpm"], 60)
            self.assertEqual(issue["after"]["bpm"], 90)
            self.assertIn(choice, issue["options"])
            repair = self.write("choice", dict(tempos=dict(slow=choice)))
            dest = self.tmp/(choice+".json")
            command(*args, "--repair", repair, "--save", dest)
            p, changes = Project.open_session(self.source, dest)
            self.assertEqual(changes, layer)
            self.assertEqual(markers(p)["speeds"][-1]["bpm"], bpm)
            if choice == "discard":
                self.assertIsNone(p.timing)
            else:
                self.assertEqual(p.timing["tempos"][name]["before"]["bpm"], 80)
            self.assertEqual(self.session.read_bytes(), before)

    def test_source_guard_and_incomplete_evidence(self):
        song = self.song.revise(parse_patch(self.song, "tempo", "90 at bar 3"))
        song.save(self.session, [])
        self.change_source()
        _, _, review = open_for_review(self.source, self.session)
        self.change_source(bpm=85)
        with self.assertRaisesRegex(ValueError, "changed on disk"):
            review.repair(dict(tempos=dict(slow="reapply")))
        other = json.loads(self.session.read_text())
        other["project"] = "other"
        with self.assertRaisesRegex(ValueError, "another project"):
            open_for_review(self.source, self.write("other", other))
        other["project"] = song.id
        other["changes"] = [{}]
        with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
            open_for_review(self.source, self.write("bad", other))
