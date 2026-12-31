"""Atomic fixed groups on ordinary projects. Paper Fold by ChatGPT (Codex)."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from batch import operation, preview_batch
from evaluate import ROOT
from lab import beat
from pluck import RATE, render
from project import BATCH_FORMAT, Project, binding, select
from test_project import command, FROM, NEW, OLD
from timeline import parse_patch

FOLD = ROOT / "examples/fold.nix"
LOW = "keys/b/crease/low"
HIGH = "keys/b/crease/high"
COLOR = "keys/b/crease/color"


def note(result, key):
    return select(result["events"], key)["effective"]


class BatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = Project(FOLD)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.path = self.tmp / "group.json"

    def variant(self, settings):
        path = self.tmp / "changed.nix"
        path.write_text("{ lib }: import " + str(FOLD) + " { inherit lib; " + settings + " }")
        return Project(path)

    def test_invert_by_frequency_without_rounding_microtones(self):
        path = self.tmp / "anchors.nix"
        path.write_text("""{lib}: with lib; lib.project {
          id = "anchors"; title = "Anchors"; bpm = 120;
          tracks.keys.score = line "test" [
            (chord { a = 36; b = tuning.cents 36 0; c = 43; } 1)
            (chord { d = 36; e = tuning.cents 36 0; f = 30; } 1)
            (chord { g = 36; h = tuning.cents 36 0; } 1)
            (chord { i = 69; j = tuning.hz 440.00000000000006; } 1)
            (chord { k = 40; l = 52; } 1)
            (chord { m = tuning.hz 440; n = tuning.hz 880; } 1)
          ];
        }""")
        p = Project(path)
        for at, direction, expected in [(0, "up", [48, 48, 43]), (1, "down", [24, 24, 30]),
                                        (3, "up", [81, 69]), (3, "down", [69, 57])]:
            with self.subTest(at=at, direction=direction):
                result = preview_batch(p, [], p.original, operation("invert", direction), at=at)["after"]
                self.assertFalse(result["issues"])
                for row, key in zip(result["batch"]["members"], expected, strict=True):
                    self.assertAlmostEqual(row["output"]["pitch"], key)
        for at in (2, 4, 5):
            result = preview_batch(p, [], p.original, operation("invert", "up"), at=at)["after"]
            self.assertEqual(result["batch"]["reason"], "invalid-batch")
            self.assertEqual(result["events"], p.original["events"])

    def test_tuned_transposition_at_range_limits(self):
        path = self.tmp / "limits.nix"
        path.write_text("""{lib}: lib.project {
          id = "limits"; title = "Limits"; bpm = 120;
          tracks.keys.score = lib.line "test" [
            (lib.note "top" (lib.tuning.cents 126 0) 1)
            (lib.note "bottom" (lib.tuning.cents 1 0) 1)
          ];
        }""")
        for at, delta, key in [(0, 1, 127), (1, -1, 0)]:
            report = command(path, "batch", "--at", at, "--transpose", delta)
            self.assertTrue(report["applied"])
            self.assertAlmostEqual(report["members"][0]["output"]["pitch"], key)
            bad = command(path, "batch", "--at", at, "--transpose", 2 * delta,
                          "--save", self.path, status=1)
            self.assertEqual(bad["reason"], "invalid-batch")
            self.assertIn("keys/test/" + ("top" if at == 0 else "bottom"), bad["detail"])
            self.assertFalse(self.path.exists())

    def test_inversion_preview_audio_reload_and_remove(self):
        args = [FOLD, "batch", "--chord", LOW, "--invert", "up"]
        preview = command(*args)
        self.assertFalse(self.path.exists())
        page = self.tmp / "listen"
        saved = command(*args, "--save", self.path, "--listen", page)
        self.assertEqual(preview["members"], saved["members"])
        self.assertEqual([m["output"]["pitch"] for m in preview["members"]], [66, 69, 74])
        self.assertEqual(json.loads(self.path.read_text())["format"], BATCH_FORMAT)
        self.assertEqual(command(FOLD, "--session", self.path, "batch-review"), preview)
        original = self.path.read_bytes()
        command(*args, "--save", self.path, status=2)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertTrue((page / "listen.html").is_file())
        a, rate = sf.read(page / "A.wav")
        b, _ = sf.read(page / "B.wav")
        delta, _ = sf.read(page / "B-minus-A.wav")
        self.assertEqual((rate, a.shape[1]), (RATE, 2))
        self.assertTrue(np.isfinite(delta).all())
        self.assertTrue(np.abs(delta).max() > 0.01)
        self.assertFalse(delta[:int(2.5 * RATE)].any())
        np.testing.assert_allclose(b - a, delta, atol=3e-7)
        base = self.tmp / "base.json"
        command(FOLD, "--session", self.path, "unbatch", "--save", base)
        self.assertEqual(json.loads(base.read_text())["changes"], [])

    def test_manual_unison_and_velocity_family_survive(self):
        p = self.tmp / "rule.json"
        hand = self.tmp / "hand.json"
        command(FOLD, "rule", "shade", "--family", HIGH, "--save", p)
        command(FOLD, "--session", p, "edit", HIGH, "--pitch", 62, "--pick", ".4", "--save", hand)
        report = command(FOLD, "--session", hand, "batch", "--at", 4, "--invert", "up", "--save", self.path)
        self.assertEqual([r["output"]["pitch"] for r in report["members"]], [66, 74, 74])
        project, layer = Project.open_session(FOLD, self.path)
        self.assertEqual(layer[:-1], project.read(hand))
        result = project.resolve(layer)["after"]
        self.assertAlmostEqual(note(result, HIGH)["velocity"], .42 * .65)
        self.assertEqual(note(result, HIGH)["params"]["pick"], .4)
        self.assertEqual(note(result, HIGH.replace("/b/", "/a/"))["pitch"], 69)
        self.assertFalse(result["memberships"]["shade"]["pending"])
        dest = self.tmp / "restore.json"
        command(FOLD, "--session", self.path, "drop", HIGH, "--save", dest, status=2)
        self.assertFalse(dest.exists())
        command(FOLD, "--session", self.path, "unbatch", "--save", dest)
        self.assertEqual(dest.read_bytes(), hand.read_bytes())

    def test_selection_is_evaluated_before_shift_and_replay(self):
        base = self.tmp / "time.json"
        command(FOLD, "gesture", LOW, "lock=1/12", "--keep-steps", "--save", base)
        report = command(FOLD, "--session", base, "batch", "--range", "4", "25/6", "--shift", "1/3",
                         "--save", self.path)
        self.assertEqual(len(report["members"]), 3)
        proj, layer = Project.open_session(FOLD, self.path)
        for _ in range(2):
            result = proj.resolve(layer)["after"]
            self.assertEqual(result["issues"], [])
            self.assertEqual(beat(note(result, LOW)["at"]), Q(53, 12))
            self.assertEqual(beat(note(result, LOW)["duration"]), Q(23, 12))
            self.assertEqual(beat(note(result, HIGH)["at"]), Q(13, 3))
        self.assertEqual(command(FOLD, "--session", self.path, "select", "--range", "4", "25/6")["count"], 0)
        self.assertTrue(select(result["events"], LOW)["gestureReport"])

    def test_prototype_or_new_member_blocks_even_unchanged_voices(self):
        p = self.project
        group = preview_batch(p, [], p.original, operation("invert", "up"), at=4)
        for settings, added in [("middle = 67;", []), ("extra = true;", ["keys/b/crease/tint"])]:
            changed = self.variant(settings)
            result = changed.resolve(group["changes"])["after"]
            self.assertEqual(result["events"], changed.original["events"])
            self.assertEqual(result["issues"][0]["code"], "batch-blocked")
            self.assertEqual(result["batch"]["added"], added)
            if not added:
                self.assertEqual(result["batch"]["members"][0]["state"], "changed")
                self.assertEqual(result["batch"]["members"][0]["changed"]["origin.pitch"], [66, 67])
            with self.assertRaises(ValueError):
                render(result, changed.clock)
        # A change outside an explicit set never recruits a new voice.
        explicit = preview_batch(p, [], p.original, operation("transpose", 2), targets=[LOW, HIGH])
        result = self.variant("extra = true;").resolve(explicit["changes"])["after"]
        self.assertTrue(result["batch"]["applied"])
        self.assertEqual(note(result, LOW)["pitch"], 64)
        self.assertEqual(note(result, "keys/b/crease/tint")["pitch"], 64)

    def test_regeneration_reuse_additions_and_blocked_export(self):
        command(OLD, "batch", "--family", FROM, "--transpose", 3, "--save", self.path)
        args = [NEW, "--session", self.path]
        report = command(*args, "batch-review", status=1)
        self.assertEqual(report["reason"], "selection-changed")
        self.assertEqual(report["added"], ["keys/bridge/c/pulses/hit-4"])
        self.assertEqual([r["state"] for r in report["members"]], ["reused-path", "changed-identity"])
        self.assertFalse(command(*args, "review", status=1)[-1]["batch"]["applied"])
        output = self.tmp / "blocked.wav"
        command(*args, "render", output, status=1)
        self.assertFalse(output.exists())
        self.assertTrue(all(e["pitch"] == 64 for e in command(*args, "inspect", status=1)["events"]))

    def test_missing_anchor_and_failed_manual_review(self):
        p = self.project
        chosen = select(p.original["events"], LOW)
        manual = [binding(chosen, {"mute": True}, "exact")]
        base = p.resolve(manual)["after"]
        group = preview_batch(p, manual, base, operation("transpose", -2), chord=LOW)
        variant = self.tmp / "lost.nix"
        variant.write_text(FOLD.read_text().replace("low = D4;", "new = D4;"))
        changed = Project(variant)
        result = changed.resolve(group["changes"])["after"]
        self.assertEqual(result["batch"]["reason"], "upstream-conflict")
        self.assertIn("Unknown address", result["batch"]["anchorError"])
        self.assertIn("missing", [r["state"] for r in result["batch"]["members"]])
        self.assertEqual(result["events"], changed.original["events"])

    def test_validation_is_atomic_and_does_not_touch_cached_project(self):
        p = self.project
        before = deepcopy(p.original)
        for action in (operation("transpose", 57), operation("shift", -1), operation("shift", 2),
                       operation("invert", "down")):
            result = preview_batch(p, [], p.original, action, track="keys")["after"]
            self.assertEqual(result["batch"]["reason"], "invalid-batch")
            self.assertEqual(result["events"], before["events"])
        self.assertEqual(p.original, before)
        command(FOLD, "batch", "--at", 0, "--shift=-1/3", "--save", self.path, status=1)
        for args in [("--target", LOW, "--target", "missing"), ("--at", "1/7"), ()]:
            command(FOLD, "batch", "--transpose", 3, *args, "--save", self.path, status=2)
        self.assertFalse(self.path.exists())

    def test_tuned_transpose_and_legato_neighbor_recalculation(self):
        p = Project(ROOT / "examples/tuning/pure.nix")
        result = preview_batch(p, [], p.original, operation("transpose", 12), at=8)["after"]
        self.assertAlmostEqual(note(result, "solo/intervals/pair")["frequencyHz"], 1100)
        self.assertAlmostEqual(note(result, "guide/drone/steady")["frequencyHz"], 1100)
        p = Project(ROOT / "examples/touch/project.nix")
        before = deepcopy(p.original)
        result = preview_batch(p, [], p.original, operation("shift", Q(-1, 3)), at=2)["after"]
        self.assertIn("wind/air/crest", result["batch"]["neighbors"])
        self.assertEqual(p.original, before)

    def test_invalid_evidence_and_downgrade_rejected(self):
        p = self.project
        group = preview_batch(p, [], p.original, operation("transpose", 2), at=0)
        layer = group["changes"]
        p.save(self.path, layer)
        data = json.loads(self.path.read_text())
        data["format"] = "nixscore-review-1"
        self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            p.read(self.path)
        for change in ({"operation": {"shift": {"num": 1, "den": 0}}},
                       {"members": []}, {"members": layer[0]["batch"]["members"] * 2}):
            with self.assertRaises(ValueError):
                p.resolve([{"batch": dict(layer[0]["batch"], **change)}])

    def test_meter_regeneration_is_reviewed_before_committing_timeline(self):
        song = ROOT / "examples/timeline/groups.nix"
        original = Project(song)
        timed = original.revise(parse_patch(original, "meter", "7/8 3+2+2 at bar 2"))
        group = preview_batch(timed, [], timed.original, operation("transpose", 2),
                              family="keys/bar-2/pulses/hit-2")
        timed.save(self.path, group["changes"])
        opened, layer = Project.open_session(song, self.path)
        self.assertEqual(opened.timing, timed.timing)
        self.assertEqual(opened.resolve(layer)["after"], group["after"])
        changed = original.resolve(layer)["after"]
        self.assertFalse(changed["batch"]["applied"])
        self.assertEqual(changed["events"], original.original["events"])
        self.assertEqual(changed["batch"]["members"][0]["state"], "kept")
        self.assertIn("effective.at", changed["batch"]["members"][1]["changed"])
