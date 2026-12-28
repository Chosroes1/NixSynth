from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import numpy as np

from evaluate import ROOT
import graph
from lab import address, beat
from pluck import RATE, render_pair
from probe import probe
from project import Project, binding, select
from scratch import preview
from test_project import command

SKETCH = ROOT/"examples/sketch.nix"
KEY = "bells/a/water/rise"


class ScratchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project(SKETCH)
        cls.keys = {address(e["ref"]) for e in cls.p.original["events"]}

    def run_expr(self, code):
        return preview(self.p, self.p.original, [], self.keys, expression=code)

    def test_query(self):
        report, data = self.run_expr("map (n: n.pitch) selection")
        self.assertEqual(report["value"][:4], [62, 65, 69, 76])
        self.assertIsNone(data)
        self.assertEqual(self.run_expr("selected.source.line")[0]["value"], self.p.sources[KEY]["line"])
        self.assertEqual(self.run_expr("builtins.attrNames tools")[0]["value"], ["late", "soften"])
        self.assertEqual(self.run_expr("project.bpm")[0]["value"], 96)
        self.assertIsNone(self.run_expr("apply (n: { pitch = n.pitch; })")[1])

    def test_atomic(self):
        for code in ["apply (n: { ref = n.ref; })", "apply (n: { velocity = true; })",
                     "apply (n: { at = 12; })", "apply (n: { params = 1; })",
                     "apply (n: { velocity = if n.pitch == 81 then 2 else 0.2; })",
                     "apply (n: { duration = 0; })", "throw \"oops\""]:
            with self.subTest(code=code), self.assertRaises(ValueError):
                self.run_expr(code)
        self.assertFalse(any(e["edit"] for e in self.p.original["events"]))

    def test_preserve_modes_and_fields(self):
        first = select(self.p.original["events"], KEY)
        old = [binding(first, {"set": {"pitch": 60, "velocity": .46}, "mute": True}, "exact")]
        before = self.p.resolve(old)["after"]
        report, new = preview(self.p, before, old, self.keys, expression="""
          apply (n: {
            pitch = n.pitch + 1;
            muted = false;
            params.pan = 0.5;
            at = lib.time.add n.at lib.third;
            duration = lib.eighth;
          })
        """)
        self.assertEqual(len(report["diff"]), 12)
        a = select(new["after"]["events"], KEY)
        self.assertEqual(a["edit"]["set"]["pitch"], 61)
        self.assertFalse(a["muted"])
        self.assertEqual(a["effective"]["velocity"], .46)
        self.assertEqual(a["effective"]["params"]["pan"], .5)
        self.assertEqual(beat(a["effective"]["at"])*3, 1)
        self.assertEqual(new["changes"][0]["mode"], "exact")
        self.assertEqual(new["changes"][1]["edit"]["transpose"], 1)
        self.assertTrue(old[0]["edit"]["mute"])

    def test_unchanged_absolute_override(self):
        first = select(self.p.original["events"], KEY)
        layer = [binding(first, {"set": {"velocity": first["effective"]["velocity"]}})]
        old = self.p.resolve(layer)["after"]
        _, study = preview(self.p, old, layer, self.keys,
                           expression="apply (n: { velocity = n.velocity; pitch = n.pitch + 2; })")
        self.assertEqual(study["changes"][0]["edit"]["set"], layer[0]["edit"]["set"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"saved.json"
            args = [SKETCH, "scratch", "--target", KEY]
            command(*args, "--expr", "selected", "--save", path, status=2)
            self.assertFalse(path.exists())
            result = command(*args, "--tool", "late", "--save", path)
            self.assertEqual(result["diff"][0]["target"], KEY)
            self.assertEqual(self.p.read(path)[0]["edit"]["shift"], dict(num=1, den=4))
            command(*args, "--tool", "soften", "--save", path, status=2)


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project(ROOT/"examples/glass.nix")
        cls.params = cls.p.original["events"][0]["effective"]["params"]

    def test_feedback(self):
        values, _ = probe(self.params, 293.664768, 1200, 8192)
        dry, left, right = values
        np.testing.assert_array_equal(left[:1367], right[:1367])
        self.assertGreater(abs(left-right).max(), .01)
        self.assertGreater(abs(dry).max(), .1)

    def test_transfer_function(self):
        prism = Project(ROOT/"examples/prism.nix")
        report, study = preview(prism, prism.original, [], {KEY}, tool="fold")
        curve = report["diff"][0]["changes"]["params.curve"][1]
        self.assertEqual((len(curve), curve[0], curve[32], curve[-1]), (65, 1, 0, -1))
        params = select(study["after"]["events"], KEY)["effective"]["params"]
        direct, metrics = probe(params, 440., 2048, 4096)
        self.assertLess(metrics["maxError"], 1e-10)
        self.assertTrue(np.any(direct))
        for code in ("lib.transfer 64 (x: x)", "lib.transfer 3 (x: 0.1)", "[ 0 0 2 ]"):
            with self.assertRaises(ValueError):
                preview(prism, prism.original, [], {KEY},
                        expression="apply (n: { params.curve = "+code+"; })")

    def test_graph_validation(self):
        for node in [dict(input="right"), dict(input="x"), dict(id="root"),
                     dict(seconds=0), dict(feedback=1), dict(op="unknown")]:
            invalid = deepcopy(self.params["graph"])
            invalid["nodes"][-1].update(node)
            with self.assertRaises(ValueError):
                graph.validate(invalid, RATE)

    def test_graph_tool(self):
        _, study = preview(self.p, self.p.original, [], {KEY}, tool="dry")
        a, b, reused = render_pair(study)
        self.assertEqual(reused, 11)
        self.assertGreater(abs(a-b).max(), .01)
        self.assertTrue(np.isfinite(b).all())
        np.testing.assert_array_equal(a[RATE:], b[RATE:])
