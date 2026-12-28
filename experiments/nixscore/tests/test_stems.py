"""Compare incremental preview with independent full, ordered float32 summation."""
from copy import deepcopy
from itertools import combinations
import unittest
from unittest.mock import patch

import numpy as np

from evaluate import ROOT
import pluck
from project import Project
from stems import StemCache, project_tracks


def note(name, start, velocity=.7, release=.18, duration=1):
    return dict(ref=dict(path=["part"], pattern="p", event=name), muted=False,
                effective=dict(pitch=60, at=dict(num=start, den=4), velocity=velocity,
                               duration=dict(num=duration, den=4), engine="pluck",
                               params=dict(pick=.2,pan=.1,decay=.24,release=release,harmonics=4)))


def song():
    return dict(length=dict(num=3,den=1),issues=[],events=[
        note("left",0,duration=2), note("hit",2), note("right",3),
        note("distant",9), note("other",2)])


def full(result, bpm, names):
    voices, frames = pluck.plan(result, bpm)
    tracks = {name:np.zeros((frames,2),np.float32) for name in sorted(set(names))}
    for name,v in zip(names,voices,strict=True):
        if v:
            tracks[name][v.start:v.end] += v.sound()
    peak = float(sum(abs(buf) for buf in tracks.values()).max())
    return tracks,peak


class StemTests(unittest.TestCase):
    def setUp(self):
        self.cache = StemCache()
        self.result = song()
        self.names = ["x"]*4 + ["y"]

    def verify(self, bpm=120):
        mix = self.cache.prepare(self.result,bpm,self.names)
        tracks,peak = full(self.result,bpm,self.names)
        gain = np.float32(.65/max(.65,peak))
        self.assertEqual(mix.gain,gain)
        for name,buf in tracks.items():
            np.testing.assert_array_equal(mix[name], buf*gain)
        np.testing.assert_array_equal(mix.mix(set(self.names)),sum(buf*gain for buf in tracks.values()))
        return mix

    def test_overlaps_release_identity_and_no_drift(self):
        initial = self.verify()
        hit = self.result["events"][1]
        for velocity in (.42,0,1,.7):
            hit["effective"]["velocity"] = velocity
            mix = self.verify()
            stats = self.cache.report["current"]["tracks"]["x"]
            self.assertEqual(stats["synthesized"],3)
            self.assertEqual(stats["reasons"],["velocity"])
            self.assertIs(initial.stems["y"],mix.stems["y"])
        np.testing.assert_array_equal(mix["x"], initial["x"])
        hit["ref"]["event"] = "other-hit"
        self.verify()
        self.assertEqual(self.cache.report["current"]["tracks"]["x"]["reasons"],["identity"])
        hit["effective"]["params"]["pan"] = -.7
        self.verify()
        self.assertEqual(self.cache.report["current"]["tracks"]["x"]["reasons"],["params"])

    def test_move_shorten_insert_delete_and_reroute(self):
        original = self.verify()
        events = self.result["events"]
        events[1]["effective"]["at"]["num"] = 12
        events[1]["effective"]["params"]["release"] = .8
        longer = self.verify()
        self.assertGreater(longer.frames,original.frames)
        self.assertIs(original.stems["y"],longer.stems["y"])
        events[1]["effective"]["duration"]["den"] = 8
        self.verify()
        events[1]["muted"] = True
        self.assertEqual(self.verify().frames,original.frames)
        events.insert(2,note("twin",3))
        self.names.insert(2,"x")
        self.verify()
        events[1]["muted"] = False
        self.verify()
        events.pop(1)
        self.names.pop(1)
        self.verify()
        self.names[2] = "y"
        self.verify()
        self.names[:] = ["z"]*len(events)
        self.assertEqual(list(self.verify().stems), ["z"])
        for e in events:
            e["muted"] = True
        self.assertFalse(self.verify()["z"].any())

    def test_tempo_length_invalidation_and_rollback(self):
        original = self.verify()
        self.result["length"]["num"] = 4
        longer = self.verify()
        self.assertGreater(longer.frames,original.frames)
        self.assertEqual(original.stems,longer.stems)
        timed = self.verify(96)
        self.assertTrue(all(timed.stems[k] is not original.stems[k] for k in original.stems))
        with patch.object(pluck,"SEED",999):
            changed = self.verify(96)
            self.assertTrue(np.any(changed["x"] != timed["x"]))
        self.verify()
        self.result["issues"] = [{"code":"missing-target"}]
        with self.assertRaises(ValueError):
            self.cache.prepare(self.result,120,self.names)
        self.result["issues"] = []
        with self.assertRaises(ValueError):
            self.cache.prepare(self.result,120,self.names[:-1])
        previous = self.cache.versions
        self.result["events"][-1]["effective"]["velocity"] = .4
        with patch.object(pluck.Voice,"sound",side_effect=ValueError("bad waveform")):
            with self.assertRaisesRegex(ValueError,"bad waveform"):
                self.cache.prepare(self.result,120,self.names)
        self.assertIs(self.cache.versions,previous)
        self.verify()

    def test_pair_shared_gain_solo_and_switch(self):
        for e in self.result["events"]:
            e["effective"]["velocity"] = .01
        loud = deepcopy(self.result)
        loud["events"][1]["effective"]["velocity"] = 1
        for i in range(5):
            loud["events"].append(note(f"loud-{i}",2,1))
        routing = self.names + ["x"]*5
        quiet = self.cache.prepare(self.result,120,self.names,partner=(loud,routing))
        self.assertLess(quiet.gain,1)
        with patch.object(pluck.Voice,"sound",side_effect=AssertionError("unexpected render")):
            big = self.cache.prepare(loud,120,routing,partner=(self.result,self.names))
        self.assertIs(quiet.stems["y"],big.stems["y"])
        self.assertEqual(quiet.gain,big.gain)
        np.testing.assert_array_equal(quiet["y"],big["y"])
        for mix,result,names in [(quiet,self.result,self.names),(big,loud,routing)]:
            tracks,_ = full(result,120,names)
            for count in range(3):
                for active in combinations(tracks,count):
                    actual = mix.mix(active)
                    expected = sum((tracks[k]*mix.gain for k in active),np.zeros_like(actual))
                    np.testing.assert_array_equal(actual,expected)
                    self.assertLessEqual(abs(actual).max(),.65001)
        expected = sum(s.samples.nbytes for s in (quiet.stems["x"],big.stems["x"],big.stems["y"]))
        self.assertEqual(self.cache.report["sampleBytes"],expected)
        single = self.cache.prepare(self.result,120,self.names)
        self.assertEqual(single.gain,1)
        self.assertEqual(len(self.cache.versions),1)
        self.assertIs(quiet.stems["x"],single.stems["x"])

    def test_graph_state_and_changed_tail(self):
        p = Project(ROOT/"examples/prism.nix")
        self.result,self.names = project_tracks(deepcopy(p.original))
        self.verify(p.bpm)
        event = self.result["events"][1]["effective"]
        event["params"]["curve"][1] = .2
        event["params"]["release"] = .25
        event["velocity"] = .3
        self.verify(p.bpm)
        self.assertEqual(self.cache.report["current"]["tracks"]["bells"]["reasons"],
                         ["params", "release", "velocity"])
