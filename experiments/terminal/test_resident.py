"""Check PCM routing without ever opening a physical audio output."""
import ctypes as c
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

from studio import Study
from pluck import RATE, frame
from resident import AudioSpec, FLOAT32, ResidentOutput, library
from stems import StemCache

SONG = Path(__file__).resolve().parents[1]/"nixscore/examples/sketch.nix"


def has_sdl():
    try:
        library()
    except ValueError:
        return False
    return True


class Queue:
    """Manually advance the input cursor without timing dependencies."""
    driver = "test"

    def __init__(self):
        self.left = 0
        self.closed = False
        self.takes = []

    def start(self, samples):
        self.takes.append(samples.copy())
        self.left = len(samples)

    def remaining(self):
        return self.left

    def clear(self):
        self.left = 0

    def close(self):
        self.closed = True


class ResidentTests(unittest.TestCase):
    def setUp(self):
        self.s = Study(project=SONG, backend="sdl", silent=True)
        self.addCleanup(lambda: self.s.player.close())
        self.p = self.s.player

    def collect(self):
        self.p.job.result(timeout=8)
        self.s.tick()
        self.assertFalse(self.s.message, self.s.message)

    def test_silent_refuses_a_non_dummy_driver(self):
        lib = Mock()
        lib.SDL_GetCurrentAudioDriver.return_value = b"other"
        with patch("resident.library", return_value=lib):
            with self.assertRaisesRegex(ValueError, "dummy"):
                ResidentOutput(True)
        lib.SDL_OpenAudioDeviceStream.assert_not_called()
        lib.SDL_QuitSubSystem.assert_called_once()

    def test_lazy_open_latest_take_and_reuse(self):
        p, s = self.p, self.s
        q = Queue()
        with patch("resident.ResidentOutput", return_value=q) as create, \
                patch("transport.sf.write", side_effect=AssertionError("unexpected WAV")):
            s.action(" ")
            p.job.result(timeout=8)
            s.action(" ")
            create.assert_not_called()
            self.assertFalse(p.active)
            self.assertIsNone(p.temp)
            s.seek(3.5)
            s.action(" ")
            self.collect()
            full = StemCache().prepare(s.result, s.bpm, s.names).mix(s.audible())
            start = frame(3.5, s.bpm)
            np.testing.assert_array_equal(q.takes[-1], full[start:])
            self.assertTrue(p.report["opened"])
            q.left -= 321
            s.tick()
            self.assertAlmostEqual(p.at, (start+321)*s.bpm/(60*RATE))
            s.action(" ")
            self.assertEqual(q.left, 0)
            self.assertFalse(p.active)
            s.action(" ")
            self.collect()
            np.testing.assert_array_equal(q.takes[-1], full[start+321:])
            s.seek(2.)
            self.collect()
            np.testing.assert_array_equal(q.takes[-1], full[frame(2., s.bpm):])
            s.execute("mute bells")
            self.collect()
            self.assertFalse(q.takes[-1].any())
            create.assert_called_once_with(True)
            self.assertFalse(p.report["opened"])
            s.reload()
            self.assertTrue(q.closed)
            self.assertEqual(s.player.backend, "sdl")
            self.assertFalse(s.player.active)

    def test_manual_pair_position_repeat_and_cancel(self):
        s, p = self.s, self.p
        q = Queue()
        p.output = q
        p.at, p.loop = 4., True
        for key in ("right", "right", "right", "i", "up", "a"):
            s.action(key)
        self.collect()
        start, end = p.report["window"]
        self.assertGreater(start, 0)
        self.assertEqual(len(q.takes[0]), end-start)
        q.left -= 1024
        s.tick()
        self.assertAlmostEqual(p.at, (start+1024)*s.bpm/(60*RATE))
        s.action("b")
        self.assertEqual(q.left, 0)
        self.collect()
        self.assertTrue(np.any(q.takes[0] != q.takes[1]))
        q.left = 0
        s.tick()
        self.collect()
        np.testing.assert_array_equal(q.takes[2], q.takes[1])
        self.assertTrue(p.report["mixReused"])
        s.action("esc")
        self.assertEqual((p.at, q.left), (4., 0))
        self.assertFalse(p.active)
        self.assertFalse(s.edits())

    def test_failure_does_not_fall_back_and_can_retry(self):
        s, p = self.s, self.p
        q = Queue()
        with patch("resident.ResidentOutput", side_effect=[ValueError("no driver"), q]):
            s.action(" ")
            p.job.result(timeout=8)
            s.tick()
            self.assertIn("no driver", s.message)
            self.assertFalse(p.active)
            self.assertIsNone(p.output)
            s.action(" ")
            self.collect()
        with patch.object(q, "remaining", side_effect=ValueError("disconnect")):
            s.tick()
        self.assertTrue(q.closed)
        self.assertFalse(p.active)
        self.assertEqual(s.message, "disconnect")

    @unittest.skipUnless(has_sdl(), "optional SDL3 library unavailable")
    def test_dummy_queue_roundtrip_and_clear(self):
        out = ResidentOutput(True)
        self.addCleanup(out.close)
        self.assertEqual(out.driver, "dummy")
        lib = out.lib
        # Hold the dummy device paused, then inspect its stream directly.
        spec = AudioSpec()
        fmt = lib.SDL_GetAudioStreamFormat
        fmt.argtypes, fmt.restype = [c.c_void_p, c.c_void_p, c.c_void_p], c.c_bool
        self.assertTrue(fmt(out.stream, None, c.byref(spec)))
        if (spec.format, spec.channels, spec.freq) != (FLOAT32, 2, RATE):
            self.skipTest("Dummy driver converts the input format")
        read = lib.SDL_GetAudioStreamData
        read.argtypes, read.restype = [c.c_void_p, c.c_void_p, c.c_int], c.c_int
        samples = StemCache().prepare(self.s.result, self.s.bpm, self.s.names).mix(self.s.audible())
        clip = samples[1234:16384].copy()
        expected = clip.copy()
        with patch.object(lib, "SDL_ResumeAudioStreamDevice", return_value=True):
            out.start(samples)
            self.assertEqual(out.remaining(), len(samples))
            out.start(clip)
            clip.fill(0)
            self.assertEqual(out.remaining(), len(expected))
            actual = np.empty_like(expected)
            self.assertEqual(read(out.stream, actual.ctypes.data, actual.nbytes), actual.nbytes)
            np.testing.assert_array_equal(actual, expected)
            self.assertEqual(out.remaining(), 0)
            out.start(samples)
            out.clear()
            self.assertEqual(out.remaining(), 0)
            with self.assertRaises(ValueError):
                out.start(samples[::2])

    @unittest.skipUnless(has_sdl(), "optional SDL3 library unavailable")
    def test_pty_dummy_output(self):
        script = Path(__file__).with_name("bench_latency.py")
        run = subprocess.run([sys.executable, "-B", script, "--rounds", "1", "--backend", "sdl"],
                             capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, (run.stderr, run.stdout[-1000:]))
        data = json.loads(run.stdout)
        self.assertIsNone(data["error"])
        rows = [r for r in data["trials"] if "output" in r]
        self.assertEqual(len(rows), 6)
        self.assertTrue(rows[0]["output"]["opened"])
        self.assertFalse(any(r["output"]["opened"] for r in rows[1:]))
        for row in rows:
            self.assertEqual(row["output"]["driver"], "dummy")
            timeline = row["timelineMs"]
            self.assertNotIn("wav", timeline)
            self.assertNotIn("spawn", timeline)
            times = [timeline[k] for k in ("pcm", "collect", "queued", "position", "advanced")]
            self.assertEqual(times, sorted(times))
            if row["cache"]["window"]:
                a, b = row["cache"]["window"]
                self.assertEqual(row["output"]["startFrame"], a)
                self.assertEqual(row["output"]["submittedFrames"], b-a)
