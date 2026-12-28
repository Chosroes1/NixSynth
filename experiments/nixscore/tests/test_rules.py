"""Fixed rule selections, review evidence, manual exceptions and rendered audio."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from evaluate import ROOT
from lab import address
from pluck import bounds, compare, render, render_pair
from project import FORMAT, RULE_FORMAT, Project, repair, select
from rules import without_rule
from scratch import preview, preview_rule
from test_project import command

EXAMPLE = ROOT/"examples/rules"
INTRO = "keys/intro/c/pulses/hit-4"
OUTRO = "keys/outro/c/pulses/hit-4"
BRIDGE = "keys/bridge/c/pulses/hit-4"
PAIR = [INTRO, OUTRO]


def fourths(result):
    return [round(e["effective"]["velocity"], 5) for e in result["events"]
            if e["ref"]["event"] == "hit-4"]


class RuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = Project(EXAMPLE/"old.nix")
        cls.new = Project(EXAMPLE/"inserted.nix")
        cls.changes = preview_rule(cls.old, cls.old.original, [], PAIR, "soften")[1]["changes"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.saved = self.tmp/"pair.json"

    def test_snapshot_and_live_reload(self):
        p = self.old
        fixed = preview(p, p.original, [], PAIR, tool="soften")[1]
        self.assertEqual(fourths(fixed["after"]), [.64, .64])
        self.assertEqual(fourths(self.new.resolve(fixed["changes"])["after"]), [.9, .64, .64])
        p.save(self.saved, self.changes)
        data = json.loads(self.saved.read_text())
        self.assertEqual(data["format"], RULE_FORMAT)
        for c in data["changes"]:
            self.assertEqual(set(c["edit"]), {"ref"})
            self.assertEqual(c["transform"], {"name":"soften", "version":1})
        for i in range(3):
            p = Project(self.new.path)
            session = p.resolve(p.read(self.saved))
            self.assertEqual(session["after"]["issues"], [])
            self.assertEqual(fourths(session["after"]), [.9, .72, .72])
            self.saved = self.tmp/f"reopen-{i}.json"
            p.save(self.saved, session["changes"])
        self.assertEqual(json.loads(self.saved.read_text()), data)
        self.assertEqual(fourths(p.original), [.9, .9, .9])

    def test_exact_and_overlap(self):
        p = self.old
        _, exact = preview_rule(p, p.original, [], PAIR, "soften", "exact")
        result = self.new.resolve(exact["changes"])
        self.assertEqual([c["code"] for c in result["checks"]], ["changed-snapshot"]*2)
        self.assertEqual(fourths(result["after"]), [.9]*3)
        with self.assertRaises(ValueError):
            preview_rule(p, exact["after"], exact["changes"], PAIR, "soften")
        with self.assertRaises(ValueError):
            preview_rule(p, p.original, [], PAIR*2, "soften")
        with self.assertRaises(ValueError):
            preview_rule(p, p.original, [], PAIR, "not-a-rule")

    def test_conflict_blocks_whole_rule_until_repair(self):
        p = Project(EXAMPLE/"reused.nix")
        study = p.resolve(self.changes)
        self.assertEqual([c["code"] for c in study["checks"]], ["reused-path", None])
        self.assertEqual(study["checks"][1]["transform"]["state"], "blocked")
        self.assertEqual(fourths(study["after"]), [.9]*3)
        with self.assertRaises(ValueError):
            render(study["after"], p.bpm)
        dest = select(p.original["events"], BRIDGE)
        updated = repair(self.changes, 0, dest)
        self.assertEqual(fourths(p.resolve(updated)["after"]), [.9, .72, .72])
        self.assertEqual(fourths(p.resolve(repair(self.changes, 0))["after"]), [.9, .9, .72])
        self.assertEqual(address(self.changes[0]["edit"]["ref"]), INTRO)

    def test_disjoint_groups_and_existing_override(self):
        path = self.tmp/"groups.nix"
        path.write_text(f'''{{lib}}: (import {EXAMPLE}/old.nix {{inherit lib;}}) // {{
          velocityRules.a = {{version = 1; apply = n: n.velocity * 0.5;}};
          velocityRules.b = {{version = 1; apply = n: 0.2;}};
        }}''')
        p = Project(path)
        _, manual = preview(p, p.original, [], [INTRO], expression="apply (n: { velocity = 0.6; })")
        _, first = preview_rule(p, manual["after"], manual["changes"], [INTRO], "a")
        self.assertEqual(fourths(first["after"]), [.6, .8])
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            preview_rule(p, first["after"], first["changes"], PAIR, "b")
        _, both = preview_rule(p, first["after"], first["changes"], [OUTRO], "b")
        self.assertEqual(fourths(both["after"]), [.6, .2])
        changed = deepcopy(both["changes"])
        changed[0]["transform"]["version"] = 2
        result = p.resolve(changed)
        self.assertEqual(result["checks"][0]["transform"]["state"], "blocked")
        self.assertEqual(result["checks"][1]["transform"]["state"], "active")
        self.assertEqual(fourths(result["after"]), [.6, .2])

    def test_deleted_moved_and_duplicate(self):
        for layout, issue in [("gone","missing-target"), ("moved","moved"),
                              ("copied","ambiguous-occurrence")]:
            with self.subTest(layout=layout):
                path = self.tmp/"song.nix"
                path.write_text(f'''{{lib}}: import {EXAMPLE}/phrase.nix {{
                  inherit lib; layout = "{layout}"; velocity = 0.9;
                }}''')
                study = Project(path).resolve(self.changes)
                self.assertEqual(study["checks"][0]["code"], issue)
                self.assertTrue(all(v == .9 for v in fourths(study["after"])))

    def test_frozen_functions_and_invalid_output(self):
        path = self.tmp/"song.nix"
        def write(rule):
            path.write_text(f'''{{lib}}: (import {EXAMPLE}/old.nix {{inherit lib;}}) // {{
              velocityRules = {{ {rule} }};
            }}''')
        write("soften = { version = 1; apply = n: n.velocity * 0.8; };")
        frozen = Project(path)
        for rule, code in [("", "missing-velocity-rule"),
                           ("soften = { version = 2; apply = n: 0.1; };", "changed-velocity-rule"),
                           *[(f'soften = {{ version = 1; apply = n: if n.occurrence == "first" then {v} else 0.3; }};',
                              "invalid-rule-velocity") for v in ["2", "false", '(throw "oops")']]]:
            with self.subTest(rule=rule):
                write(rule)
                p = Project(path)
                study = p.resolve(self.changes)
                self.assertEqual(study["checks"][0]["code"], code)
                self.assertEqual(fourths(study["after"]), [.8, .8])
                self.assertEqual(fourths(frozen.resolve(self.changes)["after"]), [.64, .64])
                self.assertEqual(without_rule(self.changes, "soften"), [])
                if code == "changed-velocity-rule":
                    _, fresh = preview_rule(p, p.original, [], PAIR, "soften")
                    self.assertEqual(fourths(fresh["after"]), [.1, .1])
                else:
                    with self.assertRaises(ValueError):
                        preview_rule(p, p.original, [], PAIR, "soften")

    def test_session_validation(self):
        self.old.save(self.saved, self.changes)
        original = json.loads(self.saved.read_text())
        for spec in [None, {}, {"name":"soften","version":True}, {"name":"soften","version":2},
                     {"name":"soften","version":1,"expr":"import ./other.nix"}]:
            data = deepcopy(original)
            data["changes"][0]["transform"] = spec
            self.saved.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                self.old.read(self.saved)
        self.saved.write_text(json.dumps(dict(original, format=FORMAT)))
        with self.assertRaises(ValueError):
            self.old.read(self.saved)

    def test_command_and_manual_exception(self):
        command(self.old.path, "rule", "soften", "--target", INTRO, "--target", OUTRO,
                "--save", self.saved)
        with_rule = self.tmp/"exception.json"
        reset = self.tmp/"reset.json"
        detached = self.tmp/"manual.json"
        args = [self.new.path, "--session"]
        command(*args, self.saved, "edit", OUTRO, "--velocity", ".5", "--save", with_rule)
        event = command(*args, with_rule, "trace", OUTRO)
        self.assertEqual(event["transform"]["state"], "overridden")
        self.assertAlmostEqual(event["transform"]["velocity"], .72)
        self.assertEqual(event["effective"]["velocity"], .5)
        self.assertEqual(self.new.read(with_rule)[1]["basis"], self.changes[1]["basis"])
        command(*args, with_rule, "edit", OUTRO, "--reset-velocity", "--save", reset)
        self.assertEqual(fourths(self.new.resolve(self.new.read(reset))["after"]), [.9, .72, .72])
        command(*args, with_rule, "unrule", "soften", "--save", detached)
        self.assertEqual(json.loads(detached.read_text())["format"], FORMAT)
        self.assertEqual(fourths(self.new.resolve(self.new.read(detached))["after"]), [.9, .9, .5])
        command(EXAMPLE/"reused.nix", "--session", self.saved, "render", self.tmp/"blocked.wav", status=1)
        self.assertFalse((self.tmp/"blocked.wav").exists())

    def test_scratch_preserves_rule_and_can_restore_computed_value(self):
        p = self.new
        result = p.resolve(self.changes)["after"]
        _, revised = preview(p, result, self.changes, [OUTRO],
                             expression="apply (n: { pitch = n.pitch + 1; velocity = 0.9; })")
        self.assertEqual(fourths(revised["after"]), [.9, .72, .9])
        _, reset = preview(p, revised["after"], revised["changes"], [OUTRO],
                           expression="apply (n: { velocity = n.inherited.velocity * 0.8; })")
        self.assertEqual(fourths(reset["after"]), [.9, .72, .72])
        self.assertEqual(select(reset["after"]["events"], OUTRO)["edit"]["transpose"], 1)
        self.assertEqual(select(reset["after"]["events"], OUTRO)["transform"]["state"], "active")

    def test_source_and_session_audio_equivalence(self):
        p = self.new
        study = p.resolve(self.changes)
        source = Project(EXAMPLE/"source.nix")
        a, b, reused = render_pair(study)
        np.testing.assert_array_equal(b, render(source.original, source.bpm))
        np.testing.assert_array_equal(b, render(study["after"], p.bpm))
        self.assertEqual(reused, 13)
        compare(study, self.tmp)
        wav_a, wav_b, delta = (sf.read(self.tmp/f"{name}.wav")[0] for name in ("A","B","B-minus-A"))
        np.testing.assert_allclose(wav_b-wav_a, delta, rtol=0, atol=2**-23)
        for target in PAIR:
            start, off, end = bounds(select(p.original["events"], target)["effective"], p.bpm)
            self.assertTrue(delta[start:off].any())
            self.assertTrue(delta[off:end].any())
            delta[start:end] = 0
        self.assertFalse(delta.any())
