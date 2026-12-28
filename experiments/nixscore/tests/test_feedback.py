"""A short output tail is not a limit on how far back a jump must reach."""
from copy import deepcopy
import unittest

import numpy as np

from blocks import BlockRenderer
from mixgraph import MixGraph
from pluck import RATE
from stems import StemCache
from test_stems import song


def echo(amount=.4, delay=137, tail=500):
    return dict(op="delay", input="@x", frames=delay, feedback=amount, tail=tail)


def graph(node):
    return MixGraph(dict(nodes=dict(fx=node, right=dict(op="delay", frames=37, input="@y"),
                                    out=dict(op="sum", inputs=["fx","right"])),
                         output="out"), ["x","y"])


class FeedbackTests(unittest.TestCase):
    def test_impulse_and_scalar_reference(self):
        x = np.random.default_rng(6).normal(size=(431, 2)).astype(np.float32)
        for d, k in ((1,.5),(7,-.4),(63,.83)):
            patch = graph(echo(k,d))
            y = np.zeros_like(x)
            for i in range(d, len(x)):
                y[i] = x[i-d] + np.float32(k)*y[i-d]
            np.testing.assert_array_equal(patch.process({"x":x}, len(x)), y)
            state = patch.history()
            parts = [patch.process({"x":b},len(b),state) for b in np.split(x,[1,7,13,58,93])]
            np.testing.assert_array_equal(np.concatenate(parts), y)
            self.assertEqual(patch.affected({"x":(9,18)}, 100), [(9+d,100)])
            self.assertEqual(patch.affected({"y":(9,18)}, 100), [(46,55)])

    def test_jump_restores_all_taps_and_does_not_consume_checkpoint(self):
        data = song()
        names = ["x"]*4 + ["y"]
        patch = graph(echo(-.78, 3601, 7202))
        cache = StemCache().prepare(data,120,names)
        full = patch.from_stems(cache,.25)
        stream = BlockRenderer(data,120,names,gain=.25,mix=patch,checkpoints=True)
        np.testing.assert_array_equal(np.concatenate(list(stream.blocks(997))), full)
        self.assertTrue(0 < stream.snapshot_bytes <= 16 << 20)
        saved = min(stream.snapshots)
        for start in (saved, saved+213, saved-1, saved+213, len(full)-757):
            part = np.concatenate(list(stream.blocks(521,start,start+757)))
            self.assertEqual(stream.resume_frame, saved if start >= saved else 0)
            np.testing.assert_array_equal(part, full[start:start+757])
            np.testing.assert_array_equal(part, patch.from_stems(cache,.25,start,start+757))
        data["events"][0]["effective"]["velocity"] = .01
        np.testing.assert_array_equal(np.concatenate(list(stream.blocks(4096))), full)
        revised = BlockRenderer(data,120,names,gain=.25,mix=patch)
        self.assertEqual(stream.affected(revised), [(3601,revised.frames)])
        longer = deepcopy(data)
        longer["length"]["num"] += 1
        after = BlockRenderer(longer,120,names,gain=.25,mix=patch)
        self.assertEqual(revised.affected(after), [(revised.frames,after.frames)])

    def test_invalid_feedback(self):
        for node in (echo(True), echo(0), echo(1), echo(-.951), echo(float("nan")),
                     echo(tail=RATE*4+1),echo(tail=75),echo(tail=500.5)):
            with self.assertRaises(ValueError):
                graph(node)
