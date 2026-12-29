"""Local auditions must match the corresponding frames of the full pair."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

from studio import Study, address, draw
from pluck import RATE, bounds, frame
from stems import StemCache
from transport import Transport, audition_window

EXAMPLES = Path(__file__).resolve().parents[1]/"nixscore/examples"


class ClipTests(unittest.TestCase):
    def open(self, song="sketch.nix", target="bells/a/water/glint"):
        s = Study(project=EXAMPLES/song, silent=True)
        self.addCleanup(s.player.close)
        s.index = next(i for i,e in enumerate(s.events) if address(e["ref"]) == target)
        s.player.at = 3.5
        return s

    def hear(self, s, key, current, other):
        s.action(key)
        self.assertIsNotNone(s.player.job, s.message)
        path, report = s.player.job.result(timeout=8)
        clip, rate = sf.read(path, always_2d=True)
        left, right = report["window"]
        self.assertEqual((rate, sf.info(path).subtype, clip.shape), (RATE, "PCM_24", (right-left, 2)))
        self.assertTrue(np.isfinite(clip).all())
        self.assertLessEqual(np.abs(clip).max(), .65001)
        self.assertIs(s.player.cache[0], current.result)
        self.assertIsNotNone(report["partner"])
        # Fresh full mix and independent 24-bit conversion before slicing.
        mix = StemCache().prepare(current.result, s.bpm, current.names,
                                  partner=(other.result, other.names))
        self.assertEqual(mix.gain, report["gain"])
        reference = path.with_name("full.wav")
        sf.write(reference, mix.mix(current.audible()), RATE, subtype="PCM_24")
        full, _ = sf.read(reference, always_2d=True)
        # A longer partner extends the shared window beyond this take's tail.
        reference = full[left:right]
        np.testing.assert_array_equal(clip[:len(reference)], reference)
        self.assertFalse(clip[len(reference):].any())
        return clip, full, report

    def test_lock_off_audition_and_cancel(self):
        s = self.open("onset/pair.nix", "glass/bar/pair/y")
        s.player.at = .25
        for key in ("i", "right", "k", "left"):
            s.action(key)
        original = s.edit_base
        a, first, ra = self.hear(s, "a", original, s)
        b, second, rb = self.hear(s, "b", s, original)
        self.assertLess(len(first), len(second))
        self.assertEqual(rb["window"][1], len(second))
        self.assertEqual(ra["window"], rb["window"])
        self.assertEqual(ra["gain"], rb["gain"])
        self.assertTrue(np.any(a != b))
        s.action("esc")
        self.assertEqual(s.player.at, .25)
        self.assertFalse(s.layer or s.undo or s.player.active)

    def test_manual_move_across_another_note_and_undo(self):
        s = self.open()
        s.action("i")
        before = s.edit_base
        s.action(("move", (27, 2)))
        self.assertNotEqual(before.index, s.index)
        self.assertIn("a/b", "".join(draw(s, 48, 16).lines(False)))
        a, full_a, ra = self.hear(s, "a", before, s)
        b, full_b, rb = self.hear(s, "b", s, before)
        left, right = ra["window"]
        self.assertEqual(ra["window"], rb["window"])
        self.assertEqual(ra["gain"], rb["gain"])
        self.assertEqual(left, frame(Fraction(7,4), s.bpm))
        self.assertEqual(right, bounds(s.note, s.bpm)[2] + frame(Fraction(1,4), s.bpm))
        self.assertTrue(a[:1000].any())  # A chord started before the window.
        self.assertTrue(np.any(a != b))
        np.testing.assert_array_equal(full_a[:left], full_b[:left])
        np.testing.assert_array_equal(full_a[right:], full_b[right:])
        s.action("\r")
        self.assertEqual(s.player.at, 3.5)
        self.assertFalse(s.player.active)
        self.assertEqual(len(s.undo), 1)
        s.action("u")
        self.assertEqual(s.note, before.note)

    def test_revise_pause_cancel_and_replay(self):
        s = self.open()
        s.action("i")
        old = s.edit_base
        s.action("up")
        self.hear(s, "b", s, old)
        s.action(" ")
        self.assertFalse(s.player.active)
        s.action(" ")
        self.assertEqual(s.panel.listening, "B")
        s.action("down")
        self.assertFalse(s.player.active)
        self.assertIsNone(s.panel.listening)
        s.action("up")
        s.action("a")
        s.action("esc")
        self.assertEqual(s.player.at, 3.5)
        self.assertEqual(s.note, old.note)
        self.assertFalse(s.undo or s.player.active)
        self.assertIsNone(s.edit_base)

    def test_multitrack_manual_solo_and_mute(self):
        s = Study(silent=True)
        self.addCleanup(s.player.close)
        s.execute("solo high")
        for mute in (False, True):
            if mute:
                s.execute("mute high")
            s.action("i")
            s.action("up")
            a, _, _ = self.hear(s, "a", s.edit_base, s)
            b, _, _ = self.hear(s, "b", s, s.edit_base)
            if mute:
                self.assertFalse(a.any() or b.any())
            else:
                self.assertTrue(np.any(a != b))
            s.action("esc")

    def test_rule_order_and_absolute_cursor_on_repeat(self):
        s = self.open("rules/inserted.nix", "keys/outro/c/pulses/hit-4")
        s.action("i")
        s.action("\t")
        s.adjust(1, pick=.5)
        s.action("\r")
        s.execute("rule soften family")
        s.action("\r")
        s.execute("order soften manual-first")
        candidate = s.panel.candidate
        self.assertEqual((s.note["velocity"], candidate.note["velocity"]), (.5, .4))
        a, _, ra = self.hear(s, "a", s, candidate)
        b, _, rb = self.hear(s, "b", candidate, s)
        self.assertEqual(ra["window"], rb["window"])
        self.assertEqual(ra["gain"], rb["gain"])
        # The loudest hit in the clip can be an unchanged neighbor.
        onset, off, end = bounds(s.note, s.bpm)
        i,j,k = (t-ra["window"][0] for t in (onset, off, end))
        np.testing.assert_array_equal(a[:i], b[:i])
        np.testing.assert_array_equal(a[k:], b[k:])
        self.assertGreater(np.sum(a[i:j]**2), np.sum(b[i:j]**2))
        self.assertTrue(np.any(a[j:k] != b[j:k]))
        self.assertEqual(s.panel.start, 10)
        process = Mock()
        process.stdout.read.side_effect = [b"POS=00:00:00.125\n", b""]
        process.poll.side_effect = [None, 0]
        s.player.loop = True
        with patch("transport.subprocess.Popen", return_value=process) as spawn, \
                patch("transport.os.set_blocking"):
            s.tick()
            self.assertIn("--start=0.000000", spawn.call_args.args[0])
            self.assertAlmostEqual(s.player.at, 10 + .125*s.bpm/60)
            s.tick()
        self.assertAlmostEqual(s.player.at, 10)
        self.assertIs(s.player.job.result(timeout=8)[1]["mixReused"], True)
        s.action("esc")
        self.assertEqual(s.player.at, 3.5)
        self.assertEqual(s.note["velocity"], .5)
        s.execute("cache")
        self.assertIn("Clip [", " ".join(s.panel.output))

    def test_long_tail_removed_shortened_or_muted(self):
        s = self.open(target="bells/c/water/glint")
        old = deepcopy(s.result)
        event = old["events"][s.index]
        event["effective"]["duration"] = {"num": 3, "den": 1}
        end = bounds(event["effective"], s.bpm)[2]
        self.assertGreater(end, frame(s.length, s.bpm))
        p = Transport(s.bpm, s.length, silent=True)
        p.temp = tempfile.TemporaryDirectory()
        with p.temp:
            for action in ("delete", "shorten", "mute"):
                new = deepcopy(s.result)
                names = s.names.copy()
                if action == "delete":
                    del new["events"][s.index]
                    del names[s.index]
                    affected = [event]
                else:
                    current = new["events"][s.index]
                    current["muted"] = action == "mute"
                    affected = [event, current]
                _, span = audition_window(affected, s.bpm, s.length)
                self.assertEqual(span[1], end)
                partner = old, s.names
                def pcm(window, active):
                    path = p.prepare(new, names, active, partner, window=window)
                    return sf.read(path, always_2d=True)[0]
                clip = pcm(span, {"bells"})
                full = pcm(None, {"bells"})
                self.assertFalse(p.report["mixReused"])
                np.testing.assert_array_equal(clip[:len(full)-span[0]], full[span[0]:])
                self.assertFalse(clip[len(full)-span[0]:].any())
                self.assertFalse(pcm(span, set()).any())
                self.assertEqual(pcm((0, 1000), {"bells"}).shape, (1000, 2))
                self.assertEqual(pcm(span, {"bells"}).shape, clip.shape)
                self.assertFalse(p.report["mixReused"])
