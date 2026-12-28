"""Streaming should not discard a previous block or wait for the whole score."""
import argparse
from pathlib import Path
import tempfile
from time import perf_counter
import unittest
from unittest.mock import patch

import numpy as np

from bench_blocks import ROOT, feed, run
from blocks import BlockRenderer
from pluck import RATE
from project import Project, binding
from stems import project_tracks


class Queue:
    """Consume part of a block on each observation once playback starts."""
    def __init__(self):
        self.chunks = []
        self.pending = self.high = 0
        self.started = self.final = None

    def clear(self):
        self.chunks.clear()
        self.pending = 0

    def append(self, block):
        self.chunks.append(block.copy())
        self.pending += len(block)
        self.high = max(self.high, self.pending)

    def resume(self):
        self.started = len(self.chunks)

    def flush(self):
        self.final = len(self.chunks)

    def remaining(self):
        if self.started:
            self.pending = max(0, self.pending-500)
        return self.pending


class StreamTests(unittest.TestCase):
    def test_bounded_queue_and_exact_end(self):
        p = Project(ROOT/"examples/cycle.nix")
        result, names = project_tracks(p.original)
        render = BlockRenderer(result, p.bpm, names, gain=.125, delay=1001)
        expected = np.concatenate(list(render.blocks(997)))
        queue, stats = Queue(), {}
        with patch("bench_blocks.sleep"):
            feed(render, 4096, queue, stats, perf_counter())
        self.assertEqual(queue.started, 2)
        self.assertEqual(queue.final, len(queue.chunks))
        self.assertLess(stats["prefillVoices"], render.rendered)
        self.assertEqual(stats["submittedFrames"], render.frames)
        self.assertLessEqual(queue.high, 4*4096)
        self.assertEqual(queue.pending, 0)
        np.testing.assert_array_equal(np.concatenate(queue.chunks), expected)

    def test_one_short_block_and_invalid_pcm(self):
        class Short:
            frames, rendered = 35, 1
            def blocks(self, size):
                yield np.full((self.frames, 2), level, np.float32)
        for level in (.1, .9, np.nan):
            q = Queue()
            if level == .1:
                feed(Short(), 128, q, {}, perf_counter())
                self.assertEqual((q.started, q.final), (1, 1))
            else:
                with self.assertRaises(ValueError):
                    feed(Short(), 128, q, {}, perf_counter())
                self.assertFalse(q.chunks)

    def test_saved_edit_verified_against_full_mix(self):
        path = ROOT/"examples/sketch.nix"
        project = Project(path)
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)/"edit.json"
            event = project.original["events"][0]
            project.save(session, [binding(event, {"set": {"velocity": .33}})])
            args = argparse.Namespace(project=path, session=session, block=997,
                                      gain=.25, delay=RATE//4, output="check")
            stats = run(args)
        self.assertTrue(stats["verifiedWav"])
        self.assertTrue(stats["patch"]["identicalSamples"])
        self.assertGreater(stats["patch"]["rebuiltFrames"], 0)
        self.assertLess(stats["patch"]["rebuiltFrames"], stats["frames"])

    def test_graph_patch_reuses_stems_and_includes_delay(self):
        path = ROOT/"examples/sketch.nix"
        project = Project(path)
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp)/"edit.json"
            event = project.original["events"][0]
            project.save(session, [binding(event, {"set": {"velocity": .33}})])
            mix = Path(tmp)/"mix.nix"
            mix.write_text("""{ tracks, sum, delay, ... }: {
              nodes.send = delay 50123 tracks.bells;
              nodes.main = sum [ tracks.bells "send" ];
              output = "main";
            }""")
            stats = run(argparse.Namespace(project=path, session=session, block=997,
                                           gain=.125, delay=0, mix=mix, output="check"))
        self.assertEqual(stats["mix"]["tailFrames"], 50123)
        patch = stats["patch"]
        self.assertEqual(len(patch["intervals"]), 2)
        self.assertEqual(patch["intervals"][1], tuple(x+50123 for x in patch["intervals"][0]))
        self.assertTrue(patch["cached"]["identicalSamples"])
        self.assertLess(patch["cached"]["voices"], patch["voices"])
