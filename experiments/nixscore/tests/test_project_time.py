"""Ordinary projects, marker overlays, and the independent stage 9 reference."""
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from bench_timeline import check_audio, query
from evaluate import ROOT
from lab import beat
from pluck import RATE, bounds, render
from production import Mixdown, render_project
from project import Project, TimelineError, binding, select
from stems import StemCache
from test_project import command
from timeline import parse_patch, preview

SONG = ROOT/"examples/timeline/project.nix"
GROUPS = SONG.with_name("groups.nix")
TURN = dict(meters=dict(turn=dict(bar=2, denominator=4, groups=[1, 1, 1])))


class ProjectTimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.patch = self.tmp/"draft.json"
        self.patch.write_text(json.dumps(TURN))
        self.session = self.tmp/"session.json"

    def test_fixed_and_follow_match_reference(self):
        song = Project(SONG)
        ref = query()
        following = song.revise(TURN)
        fixed = following.revise(parse_patch(following, "tempo", "60 at q 8 as slow"))
        for label, project, off in [("original", song, 220500), ("follow", following, 242550),
                                    ("fixed", fixed, 220500)]:
            take = query(session=ref[label])
            expected, _ = check_audio(take, StemCache(), Mixdown(None))
            self.assertEqual(project.timeline, take["timeline"])
            event = select(project.original["events"], "bells/b/water/glint")
            self.assertEqual(bounds(event["effective"], project.clock)[:2], (132300, off))
            np.testing.assert_array_equal(render_project(project.original, project.clock, project.mix), expected)

    def test_cli_reopen_wav_midi_cache_and_comparison(self):
        report = command(SONG, "timeline", "--draft", self.patch, "--cursor", "8", "--save", self.session)
        self.assertEqual(report["after"]["cursorSeconds"], {"num": 9, "den": 2})
        self.assertEqual(len(report["affected"]), 5)
        args = SONG, "--session", self.session
        self.assertEqual(command(*args, "check")["markerChanges"], 1)
        self.assertEqual(command(*args, "inspect")["timeline"]["speeds"][1]["at"]["num"], 7)
        cache = command(*args, "cache")
        self.assertEqual(cache["cold"]["mix"]["frames"], 8*RATE)
        self.assertEqual(cache["comparison"]["mix"]["frames"], 17*RATE//2)
        wav, midi = self.tmp/"take.wav", self.tmp/"take.mid"
        command(*args, "render", wav)
        self.assertEqual(sf.info(wav).frames, 17*RATE//2)
        command(*args, "midi", midi)
        tick = 0
        found = []
        for msg in mido.MidiFile(midi).tracks[0]:
            tick += msg.time
            if tick and msg.type != "end_of_track":
                found.append((tick, msg.type))
        self.assertEqual(found, [(1920, "time_signature"), (3360, "set_tempo")])
        page = self.tmp/"page"
        command(*args, "listen", page)
        np.testing.assert_array_equal(sf.read(page/"B.wav")[0], sf.read(wav)[0])
        self.assertEqual(np.count_nonzero(sf.read(page/"A.wav")[0][8*RATE:]), 0)
        if shutil.which("node"):
            subprocess.run(["node", ROOT/"tests/listen.cjs", page, "时间轴", "timeline"], check=True)

    def test_regenerate_and_recheck_selection(self):
        p = Project(GROUPS)
        event = select(p.original["events"], "keys/bar-2/pulses/hit-2")
        patch = parse_patch(p, "meter", "7/8 3+2+2 at bar 2")
        for mode in ("follow", "exact"):
            layer = [binding(event, {"transpose": 1}, mode)]
            report, _, revised = preview(p, p.resolve(layer)["after"], layer, patch, Fraction(0))
            changed = select(revised["after"]["events"], "keys/bar-2/pulses/hit-2")
            self.assertEqual(beat(event["effective"]["at"]), Fraction(9, 2))
            self.assertEqual(beat(changed["effective"]["at"]), 5)
            if mode == "exact":
                self.assertEqual(report["issues"][0]["code"], "changed-snapshot")
            else:
                self.assertEqual(report["issues"], [])
                self.assertEqual(changed["effective"]["pitch"], 68)
        shorter = p.revise(parse_patch(p, "meter", "3/4 at bar 2"))
        self.assertEqual(beat(shorter.original["length"]), Fraction(25, 2))

    def test_conflicts_are_atomic(self):
        p = Project(SONG)
        bad = dict(TURN, tempos=dict(slow=dict(position=dict(bar=2, beat=4), bpm=60)))
        self.patch.write_text(json.dumps(bad))
        report = command(SONG, "timeline", "--draft", self.patch, "--save", self.session, status=1)
        self.assertEqual(report["issues"][0]["code"], "missing-beat")
        self.assertFalse(self.session.exists())
        with self.assertRaisesRegex(TimelineError, "missing-first-tempo"):
            p.revise({"tempos": {"start": None}})
        with self.assertRaisesRegex(TimelineError, "duplicate-tempo"):
            p.revise({"tempos": {"extra": dict(position=8, bpm=65)}})
        with self.assertRaisesRegex(ValueError, "60 s"):
            p.revise({"tempos": {"start": dict(position=0, bpm=5)}})
        p.revise(parse_patch(p, "tempo", "90 at bar 3")).save(self.session, [])
        source = self.tmp/"song.nix"
        source.write_text(f'args: let p = import {SONG} args; in p // {{ timeline = p.timeline // {{ '
                          'tempos = p.timeline.tempos // { slow = { position = 8; bpm = 80; }; }; }; }')
        with self.assertRaisesRegex(TimelineError, "changed-marker"):
            Project.open_session(source, self.session)

    def test_legacy_and_combined_session(self):
        song = ROOT/"examples/sketch.nix"
        p = Project(song)
        three = p.revise(TURN)
        np.testing.assert_array_equal(render(p.original, p.clock), render(three.original, three.clock))
        restored = three.revise(parse_patch(three, "meter", "drop turn"))
        self.assertIsNone(restored.timing)
        self.assertEqual(restored.snapshot, p.snapshot)
        three.save(self.session, [])
        args = song, "--session", self.session
        target = "bells/a/water/rise"
        command(*args, "rule", "soften", "--target", target, "--save", self.tmp/"rule.json")
        command(song, "--session", self.tmp/"rule.json", "edit", target, "--transpose", "1",
                "--save", self.tmp/"all.json")
        opened, layer = Project.open_session(song, self.tmp/"all.json")
        n = select(opened.resolve(layer)["after"]["events"], target)["effective"]
        self.assertAlmostEqual(n["velocity"], .56)
        self.assertEqual(n["pitch"], 63)
        self.assertEqual(opened.timing, three.timing)
        opened.save(self.tmp/"again.json", layer)
        self.assertEqual((self.tmp/"all.json").read_bytes(), (self.tmp/"again.json").read_bytes())
