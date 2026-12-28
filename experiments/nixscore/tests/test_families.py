"""Re-select only within a track. Never substitute a new query for identity review."""
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from lab import address, beat
from pluck import bounds, render, render_pair
from project import FAMILY_FORMAT, RULE_FORMAT, Project, binding, repair, select
from rules import freeze_family
from scratch import preview_refresh, preview_rule
from test_project import command
from test_rules import EXAMPLE, INTRO, BRIDGE, OUTRO, fourths

PRE = INTRO.replace("intro", "pre")


def members(result):
    return {row["target"]: row for row in result["memberships"]["soften"]["members"]}


def states(result):
    return {key: row["state"] for key, row in members(result).items()}


class FamilyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = Project(EXAMPLE/"old.nix")
        cls.new = Project(EXAMPLE/"inserted.nix")
        cls.layer = preview_rule(cls.old, cls.old.original, [], None, "soften", family=INTRO)[1]["changes"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def project(self, code):
        path = self.tmp/"example.nix"
        path.write_text("{lib}: " + code)
        return Project(path)

    def test_insert_approve_freeze_and_audio(self):
        old, new = self.old.path, self.new.path
        pair, full, fixed = [self.tmp/name for name in ("old.json", "all.json", "fixed.json")]
        command(old, "rule", "soften", "--family", INTRO, "--save", pair)
        self.assertEqual(json.loads(pair.read_text())["format"], FAMILY_FORMAT)
        original = pair.read_bytes()
        args = [new, "--session", pair]
        report = command(*args, "members")["soften"]
        self.assertTrue(report["pending"])
        self.assertEqual(command(*args, "check")["pendingFamilies"], ["soften"])
        result = self.new.resolve(self.new.read(pair))["after"]
        self.assertEqual(fourths(result), [.9, .72, .72])
        self.assertEqual(states(result), {INTRO:"kept", OUTRO:"kept", PRE:"added"})
        self.assertEqual(members(result)[INTRO]["old"], .8)
        self.assertAlmostEqual(members(result)[PRE]["proposed"], .72)
        self.assertEqual(members(result)[PRE]["effective"], .9)
        command(*args, "freeze", "soften", "--save", fixed)
        self.assertEqual(json.loads(fixed.read_text())["format"], RULE_FORMAT)
        self.assertEqual(command(new, "--session", fixed, "members"), {})
        self.assertEqual(fourths(self.new.resolve(self.new.read(fixed))["after"]), [.9, .72, .72])
        folder = self.tmp/"listen"
        preview = command(*args, "refresh", "soften", "--listen", folder)
        self.assertEqual([item["target"] for item in preview["diff"]], [PRE])
        command(*args, "refresh", "soften", "--save", full)
        self.assertEqual(pair.read_bytes(), original)
        done = self.new.resolve(self.new.read(full))["after"]
        self.assertEqual(fourths(done), [.72]*3)
        self.assertFalse(done["memberships"]["soften"]["pending"])
        self.assertEqual(freeze_family(self.layer, "soften")[0]["transform"]["version"], 1)
        with self.assertRaisesRegex(ValueError, "No new"):
            preview_refresh(self.new, done, self.new.read(full), "soften")
        a,b,reused = render_pair(dict(before=result, after=done, bpm=self.new.bpm))
        self.assertEqual(reused, 14)
        np.testing.assert_array_equal(a, render(result, self.new.bpm))
        np.testing.assert_array_equal(b, render(done, self.new.bpm))
        a,b,delta = [sf.read(folder/f"{name}.wav")[0] for name in ("A","B","B-minus-A")]
        np.testing.assert_allclose(b-a,delta,atol=2**-23,rtol=0)
        start,off,end = bounds(select(result["events"],PRE)["effective"],self.new.bpm)
        self.assertFalse(delta[:start].any() or delta[end:].any())
        self.assertTrue(delta[start:off].any() and delta[off:end].any())

    def test_reused_address_is_not_a_shortcut(self):
        p = Project(EXAMPLE/"reused.nix")
        result = p.resolve(self.layer)["after"]
        self.assertEqual(states(result), {INTRO:"conflict", OUTRO:"kept", BRIDGE:"added"})
        self.assertEqual(members(result)[INTRO]["code"], "reused-path")
        self.assertEqual(fourths(result), [.9]*3)
        with self.assertRaises(ValueError):
            preview_refresh(p, result, self.layer, "soften")
        target = select(result["events"], BRIDGE)
        layer = repair(self.layer, 0, target)
        fixed = p.resolve(layer)["after"]
        self.assertEqual(states(fixed), {INTRO:"added", OUTRO:"kept", BRIDGE:"kept"})
        self.assertEqual(fourths(fixed), [.9, .72, .72])

    def test_reorder_move_copy_and_empty(self):
        for layout in ("reordered", "moved", "copied"):
            p = self.project(f'import {EXAMPLE}/phrase.nix {{inherit lib; layout="{layout}"; velocity=0.9;}}')
            result = p.resolve(self.layer)["after"]
            if layout == "reordered":
                self.assertEqual(states(result), {INTRO:"kept", OUTRO:"kept"})
                self.assertFalse(result["issues"])
            elif layout == "moved":
                self.assertEqual(states(result), {INTRO:"removed", OUTRO:"kept", BRIDGE:"added"})
                self.assertEqual(members(result)[INTRO]["code"], "moved")
            else:
                self.assertEqual(members(result)[INTRO]["code"], "ambiguous-occurrence")
        p = self.project(f'(import {EXAMPLE}/old.nix {{inherit lib;}}) // {{score = lib.sequence [];}}')
        empty = p.resolve(self.layer)["after"]
        self.assertEqual(states(empty), {INTRO:"removed", OUTRO:"removed"})
        self.assertEqual(len(empty["issues"]), 2)

    def test_same_pitch_time_and_cross_track(self):
        p = self.project('''let group = token: lib.occurrence token (lib.line "same" [
          (lib.chord { a=60; b=60; } 1)
        ]); in (lib.project {
          id="twins"; title="Twins"; bpm=96;
          tracks.x.score = group "one";
          tracks.y.score = group "two";
        }) // {velocityRules.soften = {version=1; apply=n: n.velocity * 0.8;};}''')
        _, study = preview_rule(p,p.original,[],None,"soften",family="x/same/a")
        result = study["after"]
        self.assertEqual(states(result), {"x/same/a":"kept"})
        self.assertEqual([address(e["ref"]) for e in result["events"] if e["edit"]], ["x/same/a"])

    def test_track_change_without_address_change_and_exact_binding(self):
        p = self.project(f'''let base = import {EXAMPLE}/old.nix {{ inherit lib; }};
          in base // {{ score = lib.mapNotes "change track"
            (n: if n.occurrence == "first" then n // {{ track = "other"; }} else n) base.score; }}''')
        result = p.resolve(self.layer)["after"]
        self.assertEqual(members(result)[INTRO]["code"], "outside-family")
        self.assertEqual(states(result), {INTRO:"removed", OUTRO:"kept"})
        self.assertEqual(fourths(result), [.8, .8])
        _, exact = preview_rule(self.old, self.old.original, [], None, "soften", "exact", family=INTRO)
        changed = self.new.resolve(exact["changes"])["after"]
        self.assertEqual(members(changed)[INTRO]["code"], "changed-snapshot")
        self.assertEqual(members(changed)[PRE]["mode"], "exact")

    def test_unusable_addition_keeps_the_previous_group(self):
        p = self.project(f'''(import {EXAMPLE}/inserted.nix {{inherit lib;}}) // {{
            velocityRules.soften = {{version=1; apply=n: if n.occurrence == "new"
              then 2 else n.velocity * 0.8;}};
        }}''')
        result = p.resolve(self.layer)["after"]
        self.assertEqual(members(result)[PRE]["code"], "invalid-rule-velocity")
        with self.assertRaisesRegex(ValueError, "invalid-rule-velocity"):
            preview_refresh(p,result,self.layer,"soften")
        self.assertEqual(fourths(result), [.9,.72,.72])

    def test_generator_identity(self):
        for rule, expected in [("ordinal",4), ("slot",3), ("beat",5)]:
            def generate(slots,count):
                return self.project(f'''(import {EXAMPLE.parent}/revision/phrase.nix {{
                  inherit lib; slots={slots}; count={count}; rule="{rule}";
                }}) // {{velocityRules.soften = {{version=1; apply=n: n.velocity * 0.8;}};}}''')
            old = generate(16,5)
            seed = next(e for e in old.original["events"] if beat(e["effective"]["at"])==Fraction(9,4))
            _, study = preview_rule(old,old.original,[],None,"soften",family=address(seed["ref"]))
            result = generate(32,7).resolve(study["changes"])["after"]
            self.assertFalse(result["issues"])
            self.assertEqual([e["effective"]["identity"]["point"]["ordinal"]
                              for e in result["events"] if e["edit"]], [expected]*2)

    def test_existing_manual_edits_survive_and_selector_is_validated(self):
        p = self.new
        edit = binding(select(p.original["events"], PRE), {"set":{"velocity":0}}, "exact")
        layer = self.layer + [edit]
        result = p.resolve(layer)["after"]
        self.assertEqual(members(result)[PRE]["proposed"], 0)
        self.assertEqual(members(result)[PRE]["mode"], "exact")
        _, study = preview_refresh(p,result,layer,"soften")
        self.assertEqual(study["changes"][-1]["mode"], "exact")
        self.assertEqual(fourths(study["after"]), [0, .72, .72])
        for invalid in [{"track":"other"}, {"mode":"exact"}, {"expr":"anything"}]:
            bad = deepcopy(layer)
            bad[0]["transform"] = deepcopy(bad[0]["transform"])
            bad[0]["transform"]["family"].update(invalid)
            with self.assertRaises(ValueError):
                p.resolve(bad)
