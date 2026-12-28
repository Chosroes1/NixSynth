"""Independent stereo formulas for named sends, returns and finite history."""
from copy import deepcopy
import unittest

import numpy as np

from blocks import BlockRenderer
from evaluate import ROOT
from mixgraph import MixGraph, load_mix
from pluck import RATE
from stems import StemCache
from test_stems import full, note, song


def graph(nodes, output="main"):
    return MixGraph(dict(nodes=nodes, output=output), ["x", "y"])


def tap(source, frames):
    return dict(op="delay", input=source, frames=frames)


def bus(*sources):
    return dict(op="sum", inputs=list(sources))


class MixTests(unittest.TestCase):
    def setUp(self):
        self.data = song()
        self.data["events"][-1] = note("tail", 11, release=.42)
        self.names = ["x"]*4 + ["y"]
        self.nodes = dict(main=bus("@x", "twice", "first", "@y"),
                          twice=tap("first", 8000), first=tap("@y", 16000))
        self.mix = graph(self.nodes)

    def stream(self, mix, active=None):
        return BlockRenderer(self.data, 120, self.names, gain=.25, mix=mix, active=active)

    def test_real_nix_routing_and_dry_bypass(self):
        folder = ROOT/"examples/estuary"
        names = "lead reply pad glass bass kick rim hat".split()
        mix = load_mix(folder/"mix.nix", names, 104)
        dry = load_mix(folder/"dry.nix", names, 104)
        d = 12721
        self.assertEqual((mix.tail, dry.tail), (d, 0))
        self.assertEqual(dry.unused, ["colour", "master", "return", "send"])
        self.assertFalse(dry.history())
        self.assertEqual(load_mix(folder/"mix.nix", names, 120).tail, 11025)
        sources = {k:np.zeros((d+2,2), np.float32) for k in names}
        sources["kick"][0] = [.4, -.2]
        sources["lead"][1] = [.2, .05]
        sources["reply"][1] = [.1, -.1]
        direct = sources["kick"] + (sources["lead"] + sources["reply"])
        expected = direct.copy()
        v = direct[1]*np.float32(1.5)
        expected[d+1] = (v/(1+abs(v))) * np.float32(.25)
        np.testing.assert_array_equal(mix.process(sources, d+2), expected)
        np.testing.assert_array_equal(dry.process(sources, d+2), direct)
        self.assertEqual(mix.affected({"kick": (10,20)}, 20000), [(10,20)])
        self.assertEqual(mix.affected({"reply": (10,20)}, 20000), [(10,20),(d+10,d+20)])

    def test_shared_tap_cascade_wrap_seek_tail_and_cached_slices(self):
        tracks, _ = full(self.data, 120, self.names)
        stream = self.stream(self.mix)
        self.assertEqual(stream.tail, 24000)
        x, y = (tracks[k]*np.float32(.25) for k in ("x","y"))
        expected = np.zeros((len(x)+24000,2), np.float32)
        for part, offset in ((x,0), (y,24000), (y,16000), (y,0)):
            expected[offset:offset+len(x)] += part
        self.assertTrue(expected[-8000:].any())
        cached = StemCache().prepare(self.data, 120, self.names)
        for size in (997, 16000, 40000):
            np.testing.assert_array_equal(np.concatenate(list(stream.blocks(size))), expected)
            for start in (1, 23999, 42007, stream.frames-1302):
                end = start+1302
                actual = np.concatenate(list(stream.blocks(size, start, end)))
                np.testing.assert_array_equal(actual, expected[start:end])
                segment = self.mix.from_stems(cached, stream.gain, start, end)
                np.testing.assert_array_equal(segment, expected[start:end])

    def test_unused_tracks_are_not_synthesized_and_mutes_are_silent(self):
        mix = graph(dict(main=tap("@y", 5), other=bus("@x")))
        stream = self.stream(mix)
        tracks, _ = full(self.data, 120, self.names)
        actual = np.concatenate(list(stream.blocks(1000)))
        self.assertEqual(stream.rendered, 1)
        self.assertFalse(actual[:5].any())
        np.testing.assert_array_equal(actual[5:], tracks["y"] * .25)
        muted = self.stream(mix, {"x"})
        self.assertFalse(np.concatenate(list(muted.blocks(1000))).any())
        self.assertEqual(muted.rendered, 0)
        self.assertEqual(mix.affected({"x": (0,12)}, 100), [])
        self.assertEqual(mix.affected({"y": (1,12)}, 15), [(6,15)])

    def test_patch_intervals_and_routing_changes(self):
        before = self.stream(self.mix)
        expected = np.concatenate(list(before.blocks(4096)))
        self.data["events"][-1]["muted"] = True
        after = self.stream(self.mix)
        changed = before.affected(after)
        self.assertEqual(changed, [(before.groups["y"][0].start, after.frames)])
        patched = expected[:after.frames].copy()
        for a,b in changed:
            patched[a:b] = np.concatenate(list(after.blocks(1021,a,b)))
        np.testing.assert_array_equal(patched, np.concatenate(list(after.blocks(4096))))
        self.assertFalse(after.affected(self.stream(graph(deepcopy(self.nodes)))))
        other = self.stream(graph(self.nodes, "first"))
        self.assertEqual(after.affected(other), [(0,other.frames)])
        self.assertEqual(self.mix.affected({"y":(2,10)}, 30000),
                         [(2,10),(16002,16010),(24002,24010)])

    def test_invalid_graphs_are_rejected_before_render(self):
        for nodes in (
            {"main": bus("missing")}, {"main": bus("@z")}, {"@x": bus("@y")},
            {"main": bus()}, {"main": bus(["@x"])}, {"main": dict(op="unknown")},
            {"main": dict(op="drive", input="@x", amount=True)},
            {"main": dict(op="gain", input="@x", amount=float("nan"))},
            {"main": dict(tap("@x", 3), typo=1)}, {"main": tap("@x", 1.5)},
            {"main": tap("@x", 0)}, {"main": tap("long", 1), "long": tap("@x", RATE*4)},
            {"main": bus("@x"), "off": tap("off", 1)},
        ):
            with self.subTest(nodes=nodes), self.assertRaises(ValueError):
                graph(nodes)
        with self.assertRaisesRegex(ValueError, "main -> fx -> main"):
            graph(dict(main=bus("fx"), fx=tap("main", 1)))
        with self.assertRaises(ValueError):
            BlockRenderer(self.data, 120, self.names, gain=.25, delay=1, mix=self.mix)
