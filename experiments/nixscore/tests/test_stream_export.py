"""Night Crossing (ChatGPT/Codex). Exercise the public CLI and actual PCM bytes."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

from evaluate import ROOT
from mixgraph import MixGraph
from pluck import RATE, STREAM_EVENTS, STREAM_SECONDS, Voice, plan, render
from project import Project
from stream_export import BLOCK, export, interval, write_blocks
from test_project import command
from test_stems import note, song

LONG = ROOT / "examples/crossing.nix"


class StreamExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.path = self.tmp / "test.wav"

    def test_full_crossing_and_two_exact_slices_including_feedback_tail(self):
        self.assertIn("60 s", command(LONG, "render", self.path, status=2))
        self.assertFalse(self.path.exists())
        stats = command(LONG, "render", self.path, "--stream")
        info = sf.info(self.path)
        self.assertEqual((info.samplerate, info.channels, info.format, info.subtype),
                         (RATE, 2, "WAV", "PCM_24"))
        self.assertEqual(info.frames, 76 * RATE)
        self.assertEqual(stats["frames"], info.frames)
        self.assertEqual(stats["tailFrames"], 66150)
        self.assertEqual(stats["renderedVoices"], 201)
        self.assertLess(stats["maxVoiceBytes"], 4 << 20)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), stats["sha256"])
        self.assertTrue(0 < stats["peak"] < 1)
        self.assertTrue(all(0 < x < stats["peak"] for x in stats["rms"]))
        for unit, bounds, start, stop in [
                ("--seconds", ("58", "64"), 58*RATE, 64*RATE),
                ("--beats", ("145", "end"), 3267810, 76*RATE)]:
            clip = self.tmp / (unit + ".wav")
            report = command(LONG, "render", clip, "--stream", unit, *bounds)
            self.assertEqual((report["startFrame"], report["stopFrame"], report["resumeFrame"]),
                             (start, stop, 0))
            self.assertEqual(report["frames"], stop-start)
            reference, _ = sf.read(self.path, start=start, stop=stop, dtype="int32")
            excerpt, _ = sf.read(clip, dtype="int32")
            np.testing.assert_array_equal(excerpt, reference)
            self.assertTrue(excerpt[-1000:].any())

    def test_pedal_catches_key_before_slowdown_and_releases_inside_ramp(self):
        inspected = command(LONG, "inspect", "--stream")
        self.assertEqual(inspected["mix"]["automationFrames"]["wake"], [0, 60*RATE, 3069360])
        held = next(e["playing"] for e in inspected["events"] if e["target"] == "keys/bar-30/lights/answer")
        self.assertEqual(held["frames"], dict(start=2623950, keyOff=2634975, releaseAt=2678453, end=2696093))
        stats = command(LONG, "render", self.path, "--stream", "--bus", "@keys", "--beats", "120", "122")
        self.assertEqual((stats["resumeFrame"], stats["renderedVoices"], stats["tailFrames"]), (60*RATE, 1, 0))
        self.assertEqual(stats["totalFrames"], 3285450)
        samples, _ = sf.read(self.path)
        up, end = (held["frames"][k] - 60*RATE for k in ("releaseAt", "end"))
        self.assertTrue(samples[:up].any())
        self.assertTrue(samples[up:end].any())
        self.assertFalse(samples[end:].any())

    def test_stream_matches_legacy_with_direct_score_and_feedback_graph(self):
        for name in ("sketch", "porcelain"):
            project = ROOT / f"examples/{name}.nix"
            ref = self.tmp / f"{name}.wav"
            expected = command(project, "render", ref)
            new = command(project, "render", self.tmp / f"{name}-new.wav", "--stream")
            self.assertEqual(expected["sha256"], new["sha256"])
            report = command(project, "render", self.tmp / f"{name}-cut.wav", "--stream",
                             "--frames", 11237, 77011)
            a, _ = sf.read(ref, start=11237, stop=77011)
            b, _ = sf.read(self.tmp / f"{name}-cut.wav")
            np.testing.assert_array_equal(a, b)
            np.testing.assert_allclose(report["rms"], np.sqrt(np.mean(b**2, axis=0)))
            self.assertEqual(report["peak"], float(abs(b).max()))

    def test_direct_long_normalizes_against_later_louder_note(self):
        data = song()
        data.update(length=dict(num=128, den=1), events=[note("loud", 500), note("soft", 480, .1)])
        with self.assertRaisesRegex(ValueError, "60 s"):
            render(data, 120)
        with patch("stems.StemCache.prepare", side_effect=AssertionError("unexpected stems")):
            full = export(data, 120, None, self.path)
            cut = self.tmp / "cut.wav"
            short = export(data, 120, None, cut, seconds=("60", "121/2"))
        self.assertEqual(short["scannedFrames"], 64*RATE)
        self.assertEqual(full["normalizationGain"], short["normalizationGain"])
        self.assertLess(short["peak"], .2)
        self.assertGreater(short["peak"], .01)
        np.testing.assert_array_equal(sf.read(cut)[0], sf.read(self.path, start=60*RATE, frames=RATE//2)[0])

    def test_saved_batch_and_session_binding(self):
        source = ROOT / "examples/fold.nix"
        session = self.tmp / "session.json"
        command(source, "batch", "--chord", "keys/b/crease/low", "--invert", "up", "--save", session)
        args = [source, "--session", session, "render"]
        ref = command(*args, self.tmp / "original.wav")
        new = command(*args, self.path, "--stream")
        self.assertEqual(new["sha256"], ref["sha256"])
        other = self.tmp / "other.wav"
        self.assertIn("another project", command(LONG, "--session", session, "render", other, "--stream", status=2))
        self.assertFalse(other.exists())

    def test_limits_apply_to_whole_plan_even_when_request_is_short(self):
        with patch("project.STREAM_EVENTS", 200), self.assertRaisesRegex(ValueError, "limited to 200 events"):
            Project(LONG, streaming=True)
        data = song()
        data["length"]["num"] = 2*STREAM_SECONDS + 1
        with self.assertRaisesRegex(ValueError, "timeline"):
            export(data, 120, None, self.path, indices=("1", "2"))
        data = song()
        data["events"] = [note("unbounded", 480, duration=96)]
        with self.assertRaisesRegex(ValueError, "voice exceeds"):
            export(data, 120, None, self.path, indices=("1", "2"))
        event = note("pedal", 0)
        event["effective"]["sustainPedal"] = dict(_type="nixscore-pedal-1", spans=[[0, 24]])
        data["events"] = [event]
        with self.assertRaisesRegex(ValueError, "voice exceeds"):
            plan(data, 120, streaming=True)
        data["events"] = [note("dense", 0, duration=88)] * 700
        with self.assertRaisesRegex(ValueError, "total voice"):
            plan(data, 120, streaming=True)
        data["events"] *= STREAM_EVENTS // 700 + 1
        with self.assertRaisesRegex(ValueError, "events"):
            plan(data, 120, streaming=True)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_twenty_minute_end_seek_needs_one_voice_and_a_finite_delay(self):
        # A large gap must not allocate the score as a dense array.
        data = song()
        data["length"]["num"] = 2*STREAM_SECONDS
        data["events"] = [note("first", 0), note("last", STREAM_SECONDS*8 - 4)]
        for event in data["events"]:
            event["inherited"] = dict(track="keys")
        tap = dict(op="delay", input="@keys", frames=RATE//2)
        mix = MixGraph(dict(nodes=dict(tap=tap), output="tap"), ["keys"])
        start = STREAM_SECONDS*RATE
        zeros = np.zeros

        def bounded(shape, *args, **kwargs):
            if isinstance(shape, tuple) and shape[0] > RATE:
                self.fail(f"Unexpected dense audio allocation: {shape}")
            return zeros(shape, *args, **kwargs)

        with patch("numpy.zeros", side_effect=bounded):
            report = export(data, 120, mix, self.path, indices=(str(start), "end"))
        self.assertEqual((report["frames"], report["resumeFrame"]), (RATE//2, start-RATE//2))
        self.assertEqual(report["renderedVoices"], 1)
        self.assertGreater(report["peak"], 0)

    def test_feedback_at_60_seconds_predates_declared_tail(self):
        data = song()
        event = note("strike", 8*58)
        event["inherited"] = dict(track="keys")
        data.update(length=dict(num=124, den=1), events=[event])
        # Eight wraps after the strike, the delay still contains it. The output
        # allowance is only one wrap and must not be used as the pre-roll.
        tap = dict(op="delay", input="@keys", frames=RATE//4, feedback=.8, tail=RATE//4)
        mix = MixGraph(dict(nodes=dict(tap=tap), output="tap"), ["keys"])
        report = export(data, 120, mix, self.path, seconds=("60", "60.05"))
        self.assertEqual(report["resumeFrame"], 0)
        self.assertGreater(report["peak"], .001)
        ref = self.tmp / "reference.wav"
        export(data, 120, mix, ref)
        np.testing.assert_array_equal(sf.read(self.path)[0], sf.read(ref, start=60*RATE, frames=RATE//20)[0])

    def test_live_limit_precedes_allocation(self):
        with patch("blocks.MAX_LIVE_BYTES", 1), patch.object(Voice, "sound") as synth:
            with self.assertRaisesRegex(ValueError, "Live voice"):
                export(song(), 120, None, self.path)
            synth.assert_not_called()
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_invalid_range_or_missing_opt_in(self):
        for bounds in [dict(seconds=("0", "0.000001")), dict(seconds=("-1", "1")),
                       dict(indices=("2", "1")), dict(indices=("1", "101")),
                       dict(indices=("1.5", "2")), dict(beats=("1/0", "end"))]:
            with self.assertRaises(ValueError):
                interval(120, 100, **bounds)
        self.assertEqual(interval(120, 10, seconds=("1/88200", "3/88200")), (0, 2))
        self.assertIn("requires --stream", command(LONG, "render", self.path, "--seconds", 0, 1, status=2))
        self.assertFalse(self.path.exists())

    def test_no_clobber_regular_file_symlink_or_racing_writer(self):
        self.path.write_bytes(b"previous")
        link = self.tmp / "link.wav"
        link.symlink_to(self.tmp / "missing")
        for path in (self.path, link):
            with self.assertRaises(FileExistsError):
                export(song(), 120, None, path)
        self.assertEqual(self.path.read_bytes(), b"previous")
        self.assertTrue(link.is_symlink())
        race = self.tmp / "race.wav"

        def late_writer(*args):
            report = write_blocks(*args)
            race.write_bytes(b"winner")
            return report

        with patch("stream_export.write_blocks", side_effect=late_writer), self.assertRaises(FileExistsError):
            export(song(), 120, None, race)
        self.assertEqual(race.read_bytes(), b"winner")

    def test_late_failure_and_readback_corruption_leave_no_file(self):
        project = Project(ROOT / "examples/touch/project.nix")
        render_args = (project.original, project.clock, project.mix, self.path)
        for bad in (np.nan, np.inf, 1., -1.):
            parts = [np.full((BLOCK, 2), .25), np.full((1, 2), bad)]
            with patch("blocks.BlockRenderer.blocks", return_value=iter(parts)), self.assertRaises(ValueError):
                export(*render_args)
            self.assertEqual(list(self.tmp.iterdir()), [])
        with patch.object(sf.SoundFile, "blocks", return_value=[np.zeros((1, 2))]):
            with self.assertRaisesRegex(ValueError, "final WAV"):
                export(*render_args)
        self.assertEqual(list(self.tmp.iterdir()), [])
