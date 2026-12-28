"""Independent observations of the pitch and velocity experiment."""
import json
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import unittest

import numpy as np

from bench_performance import audition, check_order, query, target, verify_masked
from bench_velocity import takes, verify_audio, verify_midi
from evaluate import ROOT
from lab import address
from midi_export import performance
from pluck import bounds, render
from project import Project, binding, select
from stems import StemCache, project_tracks


class PerformanceTests(unittest.TestCase):
    def test_disk_roundtrip_and_file_differences(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            a, b = takes("pair", folder, query=query)
            check_order(a, b)
            midi = verify_midi(folder, a, b, title="Pitch and dynamics")
            self.assertEqual((midi["pitch"], midi["tick"], midi["velocity"]), (76, 4920, [91, 114]))
            report = verify_audio(folder, a, b, path_field="performancePath")
            self.assertEqual(report["reusedVoices"], 14)
            self.assertFalse(report["feedbackAfterRelease"])
            page = audition(folder, a, b, report)
            self.assertTrue(page.is_file())
            if shutil.which("node"):
                subprocess.run(["node", ROOT / "tests/listen.cjs", folder, address(a["target"]),
                                "0.72 → 0.9"], check=True, stdout=subprocess.PIPE)
            raw = (folder / "A.json").read_bytes()
            self.assertEqual(json.loads(raw)["format"], "performance-study-1")
            with self.assertRaises(FileExistsError):
                takes("pair", folder, query=query)
            self.assertEqual((folder / "A.json").read_bytes(), raw)

    def test_masked_change_survives_in_history_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            a, b = takes("masked", folder, query=query)
            check_order(a, b)
            report = verify_masked(folder, a, b)
            self.assertEqual(report["reusedVoices"], 15)
            self.assertNotEqual(report["paths"][0], report["paths"][1])
            self.assertTrue(report["identicalWav"] and report["identicalMidi"])

    def test_estuary_is_an_ordinary_project_with_editable_output(self):
        project = Project(ROOT / "examples/performance/estuary.nix")
        data = query("estuary", "session")
        take = query("estuary", "render", session=data)
        self.assertEqual([len(g["members"]) for g in take["groups"]], [1, 76])
        self.assertEqual({address(e["ref"]): e["effective"] for e in project.original["events"]},
                         {address(e["ref"]): e["effective"] for e in take["after"]["events"]})
        key = address(take["target"])
        note = select(project.original["events"], key)
        self.assertEqual(note["steps"][-2:],
                         [dict(s, op="performance") for s in target(take)["performancePath"]])
        self.assertEqual(note["effective"]["pitch"], 86)
        self.assertAlmostEqual(note["effective"]["velocity"], .51264)
        # A later edit in the existing entry point must not replay the embedded chain.
        layer = [binding(note, {"transpose": -12})]
        edited = select(project.resolve(layer)["after"]["events"], key)
        self.assertEqual(edited["effective"]["pitch"], 74)
        self.assertEqual(edited["effective"]["velocity"], note["effective"]["velocity"])
        self.assertEqual(edited["steps"], note["steps"])

    def test_pitch_only_changes_attack_and_release_but_not_neighbors(self):
        session = query("pair", "session", swap=True)
        raised = query("pair", "render", session=session)
        session["steps"][-1]["bypass"] = True
        plain = query("pair", "render", session=session)
        self.assertEqual([target(t)["effective"]["pitch"] for t in (raised, plain)], [76, 64])
        cache = StemCache()
        audio = []
        midis = []
        for take in (plain, raised):
            ordered, names = project_tracks(take["after"])
            stems = cache.prepare(ordered, take["bpm"], names)
            cold = StemCache().prepare(ordered, take["bpm"], names)
            np.testing.assert_array_equal(stems["keys"], cold["keys"])
            audio.append(render(take["after"], take["bpm"]))
            midi, _ = performance(dict(take, tracks=["keys"], title="Pitch"))
            midis.append(list(midi.tracks[1]))
        self.assertEqual(cache.report["current"]["tracks"]["keys"]["reasons"], ["pitch"])
        diffs = [(a, b) for a, b in zip(*midis, strict=True) if a != b]
        self.assertEqual([x.type for x, _ in diffs], ["note_on", "note_off"])
        for a, b in diffs:
            self.assertEqual(a.note, 64)
            self.assertEqual(a.copy(note=76), b)
        start, off, end = bounds(target(raised)["effective"], raised["bpm"])
        delta = audio[1] - audio[0]
        self.assertFalse(delta[:start].any() or delta[end:].any())
        self.assertTrue(delta[start:off].any() and delta[off:end].any())

    def test_fractional_pitch_kept_until_midi_export(self):
        session = query("pair", "session")
        session["steps"][0]["params"]["semitones"] = 12.5
        take = query("pair", "render", session=session)
        self.assertEqual(target(take)["effective"]["pitch"], 76.5)
        self.assertTrue(np.isfinite(render(take["after"], take["bpm"])).all())
        with self.assertRaisesRegex(ValueError, "Unrepresentable pitch"):
            performance(dict(take, tracks=["keys"], title="Fractional"))

    def test_conflicts_stop_audio_and_midi(self):
        session = query("pair", "session")
        session["steps"][0]["params"]["semitones"] = 64
        take = query("pair", "render", session=session)
        self.assertEqual(take["after"]["issues"][0]["code"], "invalid-pitch")
        self.assertEqual(take["groups"][1]["upstream"], ["octave"])
        with self.assertRaises(ValueError):
            render(take["after"], take["bpm"])
        score, names = project_tracks(take["after"])
        with self.assertRaises(ValueError):
            StemCache().prepare(score, take["bpm"], names)
        with self.assertRaises(ValueError):
            performance(dict(take, tracks=["keys"], title="Invalid"))

    def test_random_steps_against_independent_fold(self):
        rng = random.Random(612)
        base = query("pair", "session")
        template = base["steps"][0]
        # Two overlapping scopes. Both inherit 64 and 0.9 after the generator changes.
        members = query("pair", "savedFamily")["steps"][0]["members"]
        sessions = []
        for _ in range(100):
            steps = []
            for i in range(rng.randrange(10)):
                rule, params = rng.choice([
                    ("lift", {"semitones": rng.choice([-5, -1.5, 0, 2, 6])}),
                    ("byPitch", {"threshold": rng.randrange(58, 71), "factor": rng.randrange(11)/10}),
                    ("manual", {"value": rng.randrange(11)/10}),
                    ("soften", {"factor": rng.randrange(11)/10}),
                ])
                steps.append(dict(template, name=rule, id=f"s{i}", bypass=rng.random() < .2,
                                  params=params, members=rng.sample(members, rng.randrange(3))))
            sessions.append(dict(base, steps=steps))
        rows = query("pair", "batch", sessions=sessions)
        for session, take in zip(sessions, rows, strict=True):
            self.assertFalse(take["issues"])
            self.assertEqual(len(take["events"]), 15)
            for event in take["events"]:
                expected = []
                note = {"pitch": 64, "velocity": .9}
                for step in session["steps"]:
                    if not any(m["ref"] == event["ref"] for m in step["members"]):
                        continue
                    old, writes = note.copy(), []
                    p = step["params"]
                    if not step["bypass"]:
                        if step["name"] == "lift":
                            note["pitch"] += p["semitones"]
                            writes.append("pitch")
                        elif step["name"] == "manual":
                            note["velocity"] = p["value"]
                            writes.append("velocity")
                        elif step["name"] == "soften" or note["pitch"] >= p["threshold"]:
                            note["velocity"] *= p["factor"]
                            writes.append("velocity")
                    expected.append((step["id"], old, note.copy(), writes, step["bypass"]))
                self.assertEqual([(s["id"], s["input"], s["output"], s["writes"], s["bypass"])
                                  for s in event["performancePath"]], expected)
                self.assertEqual({k: event[k] for k in note}, note)
