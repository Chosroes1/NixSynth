"""Independent checks of the pure Nix score and session experiments."""
import json
from pathlib import Path
import random
import tempfile
import unittest

import numpy as np

from bench_velocity import query, takes, verify_audio, verify_midi
from evaluate import ROOT
from lab import address
from pluck import render, render_pair
from project import Project, select
from stems import StemCache, project_tracks


class VelocityStudyTests(unittest.TestCase):
    def test_disk_roundtrip_and_file_differences(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            a, b = takes("pair", folder)
            self.assertEqual(verify_midi(folder, a, b)["velocity"], [76, 61])
            report = verify_audio(folder, a, b)
            self.assertEqual(report["reusedVoices"], 14)
            self.assertFalse(report["feedbackAfterRelease"])
            raw = (folder / "A.json").read_bytes()
            with self.assertRaises(FileExistsError):
                takes("pair", folder)
            self.assertEqual((folder / "A.json").read_bytes(), raw)
            self.assertEqual(json.loads(raw)["format"], "velocity-study-1")

    def test_ordinary_project_and_data_session_agree(self):
        project = Project(ROOT/"examples/rules/estuary.nix")
        session = query("estuary", "session")
        restored = query("estuary", "render", session=session)
        self.assertEqual([len(g["members"]) for g in restored["groups"]], [76, 1])
        stored = {address(e["ref"]): e["effective"] for e in restored["after"]["events"]}
        self.assertEqual(stored, {address(e["ref"]): e["effective"] for e in project.original["events"]})
        note = select(project.original["events"], address(restored["target"]))
        path = query("estuary", "focused", session=session)["event"]["velocityPath"]
        self.assertEqual(note["steps"][-2:], [dict(s, op="velocity") for s in path])
        self.assertEqual(note["effective"]["velocity"], .45)

    def test_manual_exception_moves_with_its_original_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = takes("manual", Path(tmp))
            for take, expected in ((a, .5), (b, .4)):
                event = select(take["after"]["events"], address(take["target"]))
                hand, = [s for s in event["velocityPath"] if s["name"] == "manual"]
                self.assertEqual(hand["params"]["value"], .5)
                self.assertEqual(event["effective"]["velocity"], expected)
            self.assertEqual(verify_midi(Path(tmp), a, b)["velocity"], [64, 51])

    def test_masked_order_does_not_invalidate_audio(self):
        layer = query("pair", "session")
        cap = layer["steps"][1]
        layer["steps"].append(dict(cap, id="hand", name="manual", params=dict(value=.5)))
        a = query("pair", "render", session=layer)["after"]
        layer["steps"][:2] = reversed(layer["steps"][:2])
        b = query("pair", "render", session=layer)["after"]
        self.assertNotEqual(a, b)
        left, right, count = render_pair(dict(before=a, after=b, bpm=108))
        np.testing.assert_array_equal(left, right)
        self.assertEqual(count, 15)
        cache = StemCache()
        for take in (a, b):
            score, names = project_tracks(take)
            cache.prepare(score, 108, names)
        self.assertEqual(cache.report["current"]["tracks"]["keys"]["synthesized"], 0)

    def test_conflict_stops_both_renderers(self):
        layer = query("pair", "session")
        layer["steps"][0]["version"] += 1
        take = query("pair", "render", session=layer)
        self.assertEqual(take["after"]["issues"][0]["code"], "changed-velocity-rule")
        with self.assertRaises(ValueError):
            render(take["after"], take["bpm"])
        result, names = project_tracks(take["after"])
        with self.assertRaises(ValueError):
            StemCache().prepare(result, take["bpm"], names)

    def test_random_overlapping_steps(self):
        # Independent scalar oracle. All notes in the new example inherit 0.9.
        rng = random.Random(712)
        base = query("pair", "session")
        step = base["steps"][0]
        members = step["members"]
        sessions = []
        for _ in range(80):
            steps = []
            for index in range(rng.randrange(9)):
                name, field = rng.choice([("soften", "factor"), ("cap", "limit"), ("manual", "value")])
                steps.append(dict(step, name=name, id=f"s{index}", bypass=rng.random() < .2,
                                  params={field: rng.randrange(11)/10},
                                  members=rng.sample(members, rng.randrange(3))))
            sessions.append(dict(base, steps=steps))
        rows = query("pair", "batch", sessions=sessions)
        for session, take in zip(sessions, rows, strict=True):
            self.assertFalse(take["issues"])
            self.assertEqual(len(take["events"]), 15)
            for e in take["events"]:
                expected = []
                v = .9
                for s in session["steps"]:
                    if not any(m["ref"] == e["ref"] for m in s["members"]):
                        continue
                    old = v
                    if not s["bypass"]:
                        value, = s["params"].values()
                        v = {"soften": old * value, "cap": min(old, value), "manual": value}[s["name"]]
                    expected.append((s["id"], old, v))
                self.assertEqual([(s["id"], s["input"], s["output"]) for s in e["velocityPath"]], expected)
