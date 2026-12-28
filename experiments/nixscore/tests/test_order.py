"""The manual velocity slot can precede or follow one named Nix rule."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from pluck import bounds, render, render_pair
from project import ORDER_FORMAT, Project, binding, select
from rules import freeze_family, without_rule
from scratch import preview, preview_policy, preview_refresh, preview_rule
from test_project import command
from test_rules import EXAMPLE, INTRO, OUTRO, fourths

PRE = INTRO.replace("intro", "pre")


def configure(p, study, action):
    return preview_policy(p, study["after"], study["changes"], "soften", action)[1]


def bind(p, velocity=.5):
    target = select(p.original["events"], OUTRO)
    layer = [binding(target, {"set":{"velocity":velocity}, "transpose":1})]
    return preview_rule(p, p.resolve(layer)["after"], layer, None, "soften", family=INTRO)[1]


class OrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project(EXAMPLE/"inserted.nix")
        cls.last = bind(cls.p)

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def test_composed_nix_rules_as_single_session_steps(self):
        p = Project(EXAMPLE/"chain.nix")
        versions = []
        for name, expected in [("softenThenCap", .6), ("capThenSoften", .48)]:
            _, take = preview_rule(p, p.original, [], [OUTRO], name)
            path = self.tmp/f"{name}.json"
            p.save(path, take["changes"])
            reopened = Project(p.path)
            result = reopened.resolve(reopened.read(path))["after"]
            self.assertEqual(fourths(result), [.9, .9, expected])
            self.assertEqual(select(result["events"], OUTRO)["velocityPath"], [
                dict(step="inherited", value=.9), dict(step="rule", name=name, value=expected)])
            versions.append(result)

        a, b = versions
        left, right, reused = render_pair(dict(before=a, after=b, bpm=p.bpm))
        self.assertEqual(reused, 14)
        np.testing.assert_array_equal(left, render(a, p.bpm))
        np.testing.assert_array_equal(right, render(b, p.bpm))
        start, off, end = bounds(select(b["events"], OUTRO)["effective"], p.bpm)
        diff = right - left
        self.assertFalse(diff[:start].any() or diff[end:].any())
        self.assertTrue(diff[start:off].any() and diff[off:end].any())

    def test_non_linear_and_changed_project(self):
        path = self.tmp/"square.nix"
        def write(version):
            path.write_text(f'''{{lib}}: (import {EXAMPLE}/inserted.nix {{inherit lib;}}) // {{
              velocityRules.soften = {{version={version}; apply=n: n.velocity * n.velocity;}};
            }}''')
        write(1)
        p = Project(path)
        last = bind(p)
        first = configure(p, last, "manual-first")
        self.assertEqual(fourths(first["after"]), [.81, .81, .25])
        self.assertEqual(fourths(last["after"]), [.81, .81, .5])
        write(2)
        # An already heard input stays available. A new one cannot silently
        # combine the earlier score with the new rule version.
        self.assertEqual(p.resolve(first["changes"]), first)
        with self.assertRaisesRegex(ValueError, "Project changed"):
            configure(p, bind(p, .3), "manual-first")
        changed = Project(path).resolve(first["changes"])
        self.assertEqual(changed["after"]["issues"][0]["code"], "changed-velocity-rule")

    def test_save_reload_bypass_and_reset(self):
        p = self.p
        first = configure(p, self.last, "manual-first")
        self.assertEqual(fourths(first["after"]), [.72,.72,.4])
        path = self.tmp/"first.json"
        p.save(path,first["changes"])
        self.assertEqual(json.loads(path.read_text())["format"], ORDER_FORMAT)
        for _ in range(2):
            fresh = Project(p.path)
            self.assertEqual(fresh.resolve(fresh.read(path)), first)
        hand = select(first["after"]["events"], OUTRO)
        self.assertEqual(hand["edit"]["set"]["velocity"], .5)
        self.assertEqual(hand["effective"]["pitch"], 65)
        self.assertEqual([x["step"] for x in hand["velocityPath"]], ["inherited","manual","rule"])
        off = configure(p,first,"bypass")
        self.assertEqual(fourths(off["after"]), [.9,.9,.5])
        self.assertEqual(configure(p,off,"enable"),first)
        self.assertEqual(configure(p,first,"rule-first"),self.last)
        frozen = p.resolve(freeze_family(off["changes"],"soften"))
        self.assertEqual(fourths(frozen["after"]), [.9,.9,.5])
        self.assertEqual(fourths(configure(p,frozen,"enable")["after"]), [.72,.72,.4])
        stripped = p.resolve(without_rule(first["changes"],"soften"))
        self.assertEqual(fourths(stripped["after"]), [.9,.9,.5])
        command(p.path,"--session",path,"edit",OUTRO,"--reset-velocity","--save",self.tmp/"reset.json")
        reset = p.resolve(p.read(self.tmp/"reset.json"))
        self.assertEqual(fourths(reset["after"]), [.72]*3)
        self.assertEqual(fourths(configure(p,reset,"bypass")["after"]), [.9]*3)

    def test_dynamic_additions_and_conflicts(self):
        old = Project(EXAMPLE/"old.nix")
        first = configure(old,bind(old),"manual-first")
        extra = binding(select(self.p.original["events"], PRE), {"set":{"velocity":.25}})
        layer = first["changes"] + [extra]
        live = self.p.resolve(layer)
        candidate = live["after"]["memberships"]["soften"]["members"][-1]
        self.assertAlmostEqual(candidate["proposed"],.2)
        _, ready = preview_refresh(self.p, live["after"], layer, "soften")
        self.assertEqual(fourths(ready["after"]), [.2,.72,.4])
        off = configure(old,first,"bypass")
        reused = Project(EXAMPLE/"reused.nix")
        conflict = reused.resolve(off["changes"])
        self.assertEqual(conflict["after"]["issues"][0]["code"], "reused-path")
        with self.assertRaises(ValueError):
            configure(reused,conflict,"enable")

    def test_scratch_input_and_zero(self):
        first = configure(self.p,self.last,"manual-first")
        def run(study, code):
            return preview(self.p,study["after"],study["changes"],[OUTRO],expression=code)
        report,_ = run(first,"[ selected.velocity selected.effectiveVelocity ]")
        self.assertEqual(report["value"], [.5,.4])
        self.assertIsNone(run(first,"apply (n: {velocity=n.velocity;})")[1])
        _, changed = run(first,"apply (n: {velocity=n.velocity + 0.1;})")
        self.assertEqual(fourths(changed["after"]), [.72,.72,.48])
        _, zero = run(first,"apply (n: {velocity=0;})")
        self.assertEqual(fourths(zero["after"]), [.72,.72,0])
        self.assertEqual(select(zero["after"]["events"], OUTRO)["edit"]["set"]["velocity"],0)

    def test_invalid_policy_and_manual_result(self):
        for bad in [dict(order="other"), dict(bypass=1), dict(bypass="true")]:
            changes = deepcopy(self.last["changes"])
            for c in changes:
                c["transform"].update(bad)
            with self.assertRaises(ValueError):
                self.p.resolve(changes)
        path = self.tmp/"range.nix"
        path.write_text(f'''{{lib}}: (import {EXAMPLE}/inserted.nix {{inherit lib;}}) // {{
          velocityRules.soften = {{version=1; apply=n: if n.velocity < 0.6 then 2 else 0.7;}};
        }}''')
        p = Project(path)
        last = bind(p)
        with self.assertRaisesRegex(ValueError,"invalid-rule-velocity"):
            configure(p,last,"manual-first")
        self.assertEqual(fourths(last["after"]), [.7,.7,.5])

    def test_cli_and_audio(self):
        p = self.p
        last, first = self.tmp/"last.json", self.tmp/"first.json"
        p.save(last,self.last["changes"])
        folder = self.tmp/"listen"
        command(p.path,"--session",last,"order","soften","manual-first","--listen",folder,"--save",first)
        args = [p.path,"--session",first]
        event = command(*args,"trace",OUTRO)
        self.assertEqual([x["value"] for x in event["velocityPath"]], [.9,.5,.4])
        command(*args,"bypass","soften","--save",self.tmp/"off.json")
        command(p.path,"--session",self.tmp/"off.json","enable","soften","--save",self.tmp/"on.json")
        self.assertEqual(p.read(first),p.read(self.tmp/"on.json"))
        revised = p.resolve(p.read(first))
        a,b,count = render_pair(dict(revised,before=self.last["after"]))
        self.assertEqual(count,14)
        np.testing.assert_array_equal(a,render(self.last["after"],p.bpm))
        np.testing.assert_array_equal(b,render(revised["after"],p.bpm))
        a,b,d = [sf.read(folder/f"{file}.wav")[0] for file in ("A","B","B-minus-A")]
        np.testing.assert_allclose(b-a,d,atol=2**-23,rtol=0)
        start,off,end = bounds(event["effective"],p.bpm)
        self.assertFalse(d[:start].any() or d[end:].any())
        self.assertTrue(d[start:off].any() and d[off:end].any())
