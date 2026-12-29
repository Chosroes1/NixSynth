"""Ordered gesture previews and the existing manual session boundary."""
from fractions import Fraction as Q
import json
from pathlib import Path
import tempfile
import unittest

from evaluate import ROOT
from gestures import parse_gesture, preview
from lab import beat
from pluck import bounds
from project import Project, select, update
from test_project import command

PAIR = ROOT / "examples/onset/pair.nix"
TARGET = "glass/bar/pair/y"


class GestureCommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "session.json"
        self.args = (PAIR, "gesture", TARGET)

    def test_snapshot_is_explicit_and_reopens_fixed(self):
        args = (*self.args, "move=1/12", "lock=-1/12", "--save", self.path)
        self.assertIn("--freeze", command(*args, status=2))
        self.assertFalse(self.path.exists())
        report = command(*args, "--freeze")
        self.assertEqual(beat(report["timing"]["after"]["off"]), Q(23,24))
        self.assertEqual(beat(report["output"]["duration"]), Q(11,24))
        self.assertNotIn("shift", report["snapshot"])
        self.assertEqual([s["name"] for s in report["steps"]], ["shift", "shiftKeepOff"])
        longer = self.path.with_suffix(".nix")
        longer.write_text(f'(import {PAIR.with_name("reopen.nix")}).longer')
        for project in (PAIR, longer):
            out = command(project, "--session", self.path, "trace", TARGET)
            self.assertEqual(beat(out["effective"]["duration"]), Q(11,24))
        command(*args, "--freeze", status=2)

    def test_blocked_intermediate_step_never_saves(self):
        for first, code in (("lock=3/8", "invalid-duration"), ("move=1/2", "onset-outside-score"),
                            ("move=-2/3", "invalid-onset"), ("gate=0", "invalid-rule-parameters")):
            with self.subTest(first=first):
                report = command(*self.args, first, "gate=1", "--freeze", "--save", self.path, status=1)
                self.assertEqual(report["issues"][0]["code"], code)
                self.assertEqual(report["steps"][1]["upstream"], ["1"])
                self.assertIsNone(report["timing"]["after"])
                self.assertFalse(self.path.exists())

    def test_order_and_boundaries(self):
        steps = ("gate=1/4", "lock=1/12")
        for actions, off in ((steps, Q(3,4)), (steps[::-1], Q(5,6)),
                             (("move=1/12","lock=1/12"), Q(23,24)),
                             (("move=-1/2", "gate=2"), Q(2))):
            report = command(*self.args, *actions)
            self.assertEqual(beat(report["timing"]["after"]["off"]), off)
        self.assertIn("gate=", command(*self.args, "gate=1/0", status=2))

    def test_timing_across_slowdown_preserves_other_edits(self):
        source = ROOT / "examples/timeline/project.nix"
        target = "bells/b/water/glint"
        command(source, "edit", target, "--velocity", ".4", "--mode", "exact", "--save", self.path)
        ruled = self.path.with_name("ruled.json")
        command(source, "--session", self.path, "rule", "soften", "--target", target, "--save", ruled)
        project, layer = Project.open_session(source, ruled)
        event = select(project.resolve(layer)["after"]["events"], target)
        for action, seconds in (("move=1", 6), ("lock=1", 5)):
            report, edit = preview(event, beat(project.score["length"]), [parse_gesture(action)])
            self.assertFalse(report["issues"])
            new = update(layer, event, edit)
            self.assertEqual(new[0]["transform"], layer[0]["transform"])
            self.assertEqual(new[0]["mode"], "exact")
            updated = project.resolve(new)["after"]
            self.assertFalse(updated["issues"])
            note = select(updated["events"], target)["effective"]
            self.assertEqual(note["velocity"], .4)
            self.assertEqual(bounds(note, project.clock)[:2], (154350, 44100 * seconds))

    def variant(self, name, expression):
        path = self.path.with_name(name + ".nix")
        path.write_text(f'(import {PAIR.with_name("reopen.nix")}).{expression}\n')
        return path

    def test_replay_disk_round_trip_append_and_freeze(self):
        longer = self.variant("longer", "longer")
        first = command(*self.args, "move=1/12", "lock=-1/12", "--keep-steps", "--save", self.path)
        self.assertEqual(first["timing"], first["replay"]["timing"])
        original = self.path.read_bytes()
        for source, off in ((PAIR, Q(23,24)), (longer, Q(13,12))):
            project, layer = Project.open_session(source, self.path)
            result = project.resolve(layer)["after"]
            self.assertFalse(result["issues"])
            event = select(result["events"], TARGET)
            self.assertEqual(beat(event["gestureReport"]["timing"]["after"]["off"]), off)
            path = self.path.with_name(source.stem + "-again.json")
            project.save(path, layer)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(project.resolve(project.read(path))["after"], result)
        appended = self.path.with_name("next.json")
        trace = command(longer, "--session", self.path, "gesture", TARGET, "move=-1/12", "--save", appended)
        self.assertEqual(len(trace["replay"]["steps"]), 3)
        self.assertEqual(beat(trace["replay"]["timing"]["after"]["off"]), 1)
        frozen = self.path.with_name("snapshot.json")
        command(PAIR, "--session", self.path, "gesture", TARGET, "--freeze", "--save", frozen)
        self.assertEqual(json.loads(frozen.read_bytes())["format"], "nixscore-review-1")
        note = command(longer, "--session", frozen, "trace", TARGET)["effective"]
        self.assertEqual(beat(note["duration"]), Q(11,24))
        self.assertEqual(self.path.read_bytes(), original)

    def test_replay_does_not_mask_a_failed_step(self):
        short = self.variant("short", "phrase { gate = { num = 1; den = 12; }; }")
        command(*self.args, "move=1/12", "lock=1/12", "gate=1/4", "--keep-steps", "--save", self.path)
        args = short, "--session", self.path
        row, = command(*args, "review", status=1)
        self.assertEqual(row["code"], "invalid-duration")
        self.assertIsNone(row["effective"])
        report = row["gestureReport"]
        self.assertIsNone(report["timing"]["after"])
        self.assertEqual(report["issues"][0]["id"], "2")
        self.assertEqual(report["steps"][2]["upstream"], ["2"])
        event = command(*args, "trace", TARGET, status=1)
        self.assertEqual(event["effective"], event["inherited"])
        for op in ("render", "midi", "listen"):
            dest = self.path.with_name(op)
            self.assertEqual(command(*args, op, dest, status=1)["issues"], report["issues"])
            self.assertFalse(dest.exists())
        repaired = self.path.with_name("repaired.json")
        command(*args, "drop-step", TARGET, "0", "--save", repaired, status=2)
        self.assertFalse(repaired.exists())
        command(*args, "drop-step", TARGET, "2", "--save", repaired)
        now = command(short, "--session", repaired, "trace", TARGET)
        self.assertEqual([a["name"] for a in now["edit"]["gestures"]], ["shift", "setGate"])
        self.assertEqual(beat(now["gestureReport"]["timing"]["after"]["off"]), Q(5,6))

    def test_identity_before_steps_and_retarget(self):
        other = self.variant("other", 'phrase { token = "replacement"; }')
        longer = self.variant("longer", "longer")
        moved = self.variant("moved", 'phrase { key = "again"; }')
        command(*self.args, "move=1/12", "--mode", "exact", "--keep-steps", "--save", self.path)
        for source, code in ((other, "reused-path"), (longer, "changed-snapshot"), (moved, "moved")):
            row, = command(source, "--session", self.path, "review", status=1)
            self.assertEqual(row["code"], code)
            self.assertNotIn("gestureReport", row)
        dest = self.path.with_name("repair.json")
        target = TARGET.replace("bar", "again")
        command(moved, "--session", self.path, "retarget", TARGET, target, "--save", dest)
        note = command(moved, "--session", dest, "trace", target)
        self.assertEqual(beat(note["effective"]["at"]), Q(7,12))

    def test_manual_layer_then_steps_with_timeline_and_rules(self):
        source = ROOT / "examples/timeline/project.nix"
        target = "bells/b/water/glint"
        project = Project(source).revise({"meters":{"turn":{"bar":2, "denominator":4, "groups":[1,1,1]}}})
        event = select(project.original["events"], target)
        manual = dict(ref=event["ref"], shift=dict(num=1,den=2),
                      set=dict(duration=dict(num=2,den=1), velocity=.4))
        layer = update([], event, manual, "exact")
        layer[0]["transform"] = dict(name="soften", version=1, order="manual-first")
        old = self.path.with_name("old.json")
        project.save(old, layer)
        command(source, "--session", old, "gesture", target, "lock=1/2", "--keep-steps", "--save", self.path)
        reopened, current = Project.open_session(source, self.path)
        self.assertEqual(reopened.timing, project.timing)
        self.assertEqual(current[0]["transform"], layer[0]["transform"])
        self.assertEqual(current[0]["mode"], "exact")
        result = reopened.resolve(current)["after"]
        self.assertFalse(result["issues"])
        note = select(result["events"], target)["effective"]
        self.assertEqual((beat(note["at"]), beat(note["duration"])), (7, Q(3,2)))
        self.assertAlmostEqual(note["velocity"], .32)
        changed = self.path.with_name("draft.json")
        command(source, "--session", self.path, "scratch", "--target", target,
                "--expr", "apply (n: { at = 8; duration = 1; })", "--save", changed)
        row = command(source, "--session", changed, "trace", target)
        self.assertEqual(len(row["gestureReport"]["steps"]), 3)
        self.assertEqual(beat(row["gestureReport"]["timing"]["after"]["off"]), 9)
        self.assertEqual(row["edit"]["set"], manual["set"])
        restored = self.path.with_name("restored.json")
        command(source, "--session", self.path, "drop-step", target, "1", "--save", restored)
        self.assertEqual(json.loads(restored.read_bytes()), json.loads(old.read_bytes()))
        data = json.loads(self.path.read_bytes())
        data["format"] = "nixscore-timeline-1"
        self.path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            Project.open_session(source, self.path)

    def test_reject_invalid_study(self):
        command(*self.args, "move=1/12", "--keep-steps", "--save", self.path)
        study = json.loads(self.path.read_bytes())
        self.assertEqual(study["format"], "nixscore-gesture-study-1")
        for invalid in ([], None, ["move"], [{"name":"unknown","amount":{"num":1,"den":2}}],
                        [{"name":"shift","amount":{"num":True,"den":12}}],
                        [{"name":"shift","amount":{"num":1,"den":0}}]):
            study["changes"][0]["edit"]["gestures"] = invalid
            self.path.write_text(json.dumps(study))
            with self.assertRaises(ValueError):
                Project.open_session(PAIR, self.path)

    def test_four_independent_moves_match_swing_score(self):
        from bench_onset import query
        from gestures import append_steps

        project = Project(PAIR.with_name("original.nix"))
        for label, action in (("A", "move=1/6"), ("B", "lock=1/6")):
            path = self.path.with_name(label + ".json")
            layer = []
            for i in (1,3,5,7):
                event = select(project.original["events"], f"glass/home/1/glass-dm-full/step-{i}")
                layer = update(layer, event, append_steps(event, [parse_gesture(action)]))
            project.save(path, layer)
            replay = project.resolve(project.read(path))["after"]
            self.assertFalse(replay["issues"])
            expected = query("render", version=label)["after"]
            self.assertEqual(len(replay["events"]), 455)
            self.assertEqual(sum("gestureReport" in e for e in replay["events"]), 4)
            for e, ref in zip(replay["events"], expected["events"], strict=True):
                self.assertEqual(e["ref"], ref["ref"])
                self.assertEqual(e["effective"], ref["effective"])
