"""Compare a causal block stream with independent whole-score references."""
from copy import deepcopy
import unittest

import numpy as np

from blocks import BlockRenderer, Echo
from evaluate import ROOT
from pluck import RATE
from project import Project
from stems import StemCache, project_tracks
from test_stems import full, note, song


def echo_reference(dry, delay):
    out = np.zeros((len(dry)+delay, 2), np.float32)
    out[:len(dry)] = dry
    if delay:
        out[delay:] += dry * np.float32(.25)
    return out


class BlockTests(unittest.TestCase):
    def setUp(self):
        self.data = song()
        self.names = ["x"]*4 + ["y"]

    def render(self, **overrides):
        return BlockRenderer(self.data, 120, self.names, **{"gain": .25, **overrides})

    def test_stream_starts_before_later_notes_and_preserves_addition_order(self):
        # Unsorted, coincident and overlapping notes including percussion noise.
        extra = note("third", 1, duration=5)
        extra["effective"]["engine"] = "hat"
        del extra["effective"]["params"]["harmonics"]
        self.data["events"].insert(2, extra)
        self.names.insert(2, "x")
        ref = StemCache().prepare(self.data, 120, self.names)
        for active in ({"x", "y"}, {"y"}, set()):
            stream = self.render(gain=ref.gain, active=active)
            for size in (127, 4096, ref.frames+1):
                iterator = stream.blocks(size)
                first = next(iterator)
                if size == 127:
                    self.assertEqual(stream.rendered, int("x" in active))
                blocks = [first, *iterator]
                self.assertTrue(all(len(block) == size for block in blocks[:-1]))
                self.assertEqual(stream.rendered, sum(n in active for n in self.names))
                np.testing.assert_array_equal(np.concatenate(blocks), ref.mix(active))

    def test_delay_wrap_and_variable_callback_lengths(self):
        dry = np.random.default_rng(35).normal(size=(300, 2)).astype(np.float32)
        for delay in (0, 1, 17, 40, 331):
            effect = Echo(delay)
            pieces = [effect.process(part) for part in np.split(dry, [3, 18, 37, 38, 74, 252])]
            pieces.append(effect.process(np.zeros((delay, 2), np.float32)))
            np.testing.assert_array_equal(np.concatenate(pieces), echo_reference(dry, delay))

    def test_seek_inside_echo_tail_and_repeated_runs(self):
        self.data["events"][-1] = note("last", 11, release=.35)
        tracks, _ = full(self.data, 120, self.names)
        for delay in (251, 20007):
            expected = echo_reference(sum(t*np.float32(.25) for t in tracks.values()), delay)
            stream = self.render(delay=delay)
            self.assertTrue(expected[-delay:].any())
            for size in (251, 1024, 32768):
                np.testing.assert_array_equal(np.concatenate(list(stream.blocks(size))), expected)
                for start in (9, 10001, len(expected)-delay):
                    actual = np.concatenate(list(stream.blocks(size, start, start+203)))
                    np.testing.assert_array_equal(actual, expected[start:start+203])
                # The longer history reaches back into the previous release.
                self.assertEqual(stream.rendered, 1 if delay == 251 else 2)
            self.assertEqual(list(stream.blocks(16, 7, 7)), [])

    def test_rebuild_only_direct_and_delayed_intervals(self):
        before = self.render(delay=22050)
        old = np.concatenate(list(before.blocks(512)))
        v = before.groups["x"][1]
        for change in ("velocity", "move", "delete", "release", "mute"):
            revised = deepcopy(self.data)
            names = self.names.copy()
            event = revised["events"][1]
            if change == "velocity":
                event["effective"]["velocity"] = .42
            elif change == "move":
                event["effective"]["at"]["num"] = 10
            elif change == "delete":
                del revised["events"][1], names[1]
            elif change == "release":
                event["effective"]["params"]["release"] = 2.
            else:
                event["muted"] = True
            after = BlockRenderer(revised, 120, names, gain=.25, delay=22050)
            intervals = before.affected(after)
            if change == "velocity":
                self.assertEqual(intervals, [(v.start, v.end), (v.start+22050, v.end+22050)])
            patched = np.zeros((after.frames, 2), np.float32)
            count = min(len(old), after.frames)
            patched[:count] = old[:count]
            for start, end in intervals:
                patched[start:end] = np.concatenate(list(after.blocks(997, start, end)))
            tracks, _ = full(revised, 120, names)
            expected = echo_reference(sum(t*np.float32(.25) for t in tracks.values()), 22050)
            np.testing.assert_array_equal(patched, expected)
        self.assertEqual(before.affected(before), [])
        self.assertEqual(before.affected(self.render()), [(0, before.dry_frames)])
        self.assertEqual(before.affected(self.render(gain=.5, delay=22050)), [(0, before.frames)])

    def test_graph_feedback_seek_matches_full_mix(self):
        p = Project(ROOT/"examples/prism.nix")
        data, names = project_tracks(p.original)
        ref = StemCache().prepare(data, p.bpm, names)
        expected = ref.mix(set(names))
        stream = BlockRenderer(data, p.bpm, names, gain=ref.gain)
        actual = np.concatenate(list(stream.blocks(193, 10241, 20100)))
        np.testing.assert_array_equal(actual, expected[10241:20100])

    def test_validation_and_pending_conflicts(self):
        for invalid in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                next(self.render().blocks(invalid))
        with self.assertRaises(ValueError):
            next(self.render().blocks(32, -1))
        with self.assertRaises(ValueError):
            self.render(delay=RATE*4+1)
        with self.assertRaises(ValueError):
            self.render(gain=float("nan"))
        self.data["issues"].append({"code":"reused-path"})
        with self.assertRaisesRegex(ValueError, "reused-path"):
            self.render()
