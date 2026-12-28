"""Time-varying gain and drive must not restart at a seek or a block edge."""
from fractions import Fraction
import unittest
import numpy as np

from blocks import BlockRenderer
from evaluate import ROOT
from mixgraph import MixGraph, load_mix
from pluck import frame
from stems import StemCache
from test_stems import song


def point(num, den, value):
    return dict(at=dict(num=num, den=den), value=value)


def graph(mode, points, bpm=120):
    lane = dict(mode=mode,points=points)
    nodes = dict(fader=dict(op="gain",amount=lane,input="@x"))
    return MixGraph(dict(nodes=nodes,output="fader"),["x"],bpm)


class LaneTests(unittest.TestCase):
    def test_rational_interpolation_hold_and_boundaries(self):
        pts = [point(1,3,0),point(2,3,1),point(1,1,.25)]
        x = np.ones((22054,2),np.float32)
        for mode in ("linear","hold"):
            mix = graph(mode,pts)
            expected = np.zeros_like(x)
            if mode == "linear":
                expected[7350:14700] = np.arange(7350)[:,None]/7350
                expected[14700:22050] = 1-.75*np.arange(7350)[:,None]/7350
            else:
                expected[14700:22050] = 1
            expected[22050:] = .25
            np.testing.assert_array_equal(mix.process({"x":x},len(x)), expected)
            np.testing.assert_array_equal(mix.process({"x":x[:15]},15,start=14699),expected[14699:14714])
            data = song()
            stream = BlockRenderer(data,120,["x"]*5,gain=.25,mix=mix)
            cached = StemCache().prepare(data,120,["x"]*5)
            ref = mix.from_stems(cached,.25)
            section = np.concatenate(list(stream.blocks(127,8900,22053)))
            np.testing.assert_array_equal(section,ref[8900:22053])
            np.testing.assert_array_equal(section,mix.from_stems(cached,.25,8900,22053))

    def test_project_lane_positions_and_drive(self):
        patch = load_mix(ROOT/"examples/estuary/tide.nix",
                         "lead reply pad bass glass rim hat kick".split(),104)
        self.assertEqual(patch.describe()["automationFrames"]["return"][1],
                         frame(Fraction(49,3),104))
        at = frame(Fraction(32),104)
        self.assertEqual(patch.lanes["colour"].samples(at-1,2).tolist(),
                         [[1.0],[float(np.float32(1.8))]])

    def test_reject_collisions_bad_points_and_tempo(self):
        for points in ([], [point(1,0,.2)], [point(-1,3,.2)], [point(0,1,True)],
                       [point(1,1,1),point(0,1,.2)], [point(0,1,1),point(1,999999,.4)]):
            with self.assertRaises(ValueError):
                graph("hold",points)
        with self.assertRaises(ValueError):
            graph("spline",[point(0,1,1)])
        with self.assertRaises(ValueError):
            BlockRenderer(song(),104,["x"]*5,gain=.25,mix=graph("linear",[point(0,1,1)]))
