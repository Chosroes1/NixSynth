"""Timing is descriptive. Assert ordering and playback semantics, never speed."""
from concurrent.futures import Future
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from bench_latency import measure
from transport import Transport


class LatencyTests(unittest.TestCase):
    def test_first_status_and_fragmented_reads(self):
        player = Transport(120, 16, silent=True)
        self.addCleanup(player.close)
        player.job = Future()
        player.job.set_result(("preview.wav", {}))
        process = Mock()
        process.poll.return_value = None
        process.stdout.read.side_effect = [
            b"AO: [null]\nPOS=00:00:01.250\n", b"\nPO", b"S=00:00:02.0",
            b"75\n\nPOS=00:00:03.500\n",
        ]
        with patch("transport.subprocess.Popen", return_value=process) as spawn, \
                patch("transport.os.set_blocking"):
            player.poll()
        self.assertIn("--term-status-msg=POS=${time-pos/full}\n", spawn.call_args.args[0])
        self.assertIn("--ao=null", spawn.call_args.args[0])
        self.assertEqual(player.at, 2.5)
        player.poll()
        player.poll()
        self.assertEqual(player.at, 2.5)
        player.poll()
        self.assertEqual(player.at, 7)
        self.assertEqual(player.buffer, b"")

    def test_failed_render_is_recorded(self):
        with patch.object(Transport, "_render", side_effect=ValueError("render failed")):
            report = measure(1, False)
        self.assertIn("render failed", report["error"])
        self.assertEqual(report["medianMs"], {})
        row, = report["trials"]
        self.assertEqual(row["error"], report["error"])
        self.assertEqual(row["case"], "cold")
        self.assertNotIn("spawn", row["timelineMs"])

    @unittest.skipUnless(shutil.which("mpv"), "mpv unavailable")
    def test_real_loop_null_output(self):
        script = Path(__file__).with_name("bench_latency.py")
        result = subprocess.run([sys.executable, "-B", script, "--rounds", "1"],
                                capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, (result.stderr, result.stdout[-1200:]))
        data = json.loads(result.stdout)
        self.assertIsNone(data["error"])
        self.assertEqual(data["output"], "null")
        rows = data["trials"]
        self.assertEqual([r["id"] for r in rows], list(range(1, 9)))
        self.assertEqual([r["case"] for r in rows],
                         ["cold", "edit", "changed", "repeat", "preview", "pair", "switchB", "switchA"])
        for row in rows:
            self.assertIsNone(row["error"])
            self.assertTrue(all(ms >= 0 for ms in row["ms"].values()))
            t = row["timelineMs"]
            if row["case"] in ("edit", "preview"):
                steps = "key resolveStart applyStart applyEnd resolveEnd draw frame"
            else:
                steps = "key request submit worker wav collect spawn positionData position advanced progressFrame"
                self.assertGreater(row["observedBeat"], row["startBeat"])
            stamps = [t[k] for k in steps.split()]
            self.assertEqual(stamps, sorted(stamps))
        self.assertEqual(rows[2]["cache"]["reusedTracks"], 7)
        self.assertEqual(rows[2]["cache"]["voices"], 5)
        self.assertTrue(rows[3]["cache"]["mixReused"])
        pair = rows[-3:]
        self.assertEqual([r["version"] for r in pair], ["A", "B", "A"])
        self.assertEqual([r["velocity"] for r in pair], [.46, .35, .46])
        self.assertEqual(len({r["startBeat"] for r in pair}), 1)
        self.assertEqual(len({r["cache"]["gain"] for r in pair}), 1)
        self.assertTrue(all(r["cache"]["window"] is None for r in (rows[0], rows[2], rows[3])))
        left, right = pair[0]["cache"]["window"]
        self.assertGreater(left, 0)
        for row in pair:
            self.assertEqual(row["cache"]["window"], [left, right])
            self.assertEqual(row["cache"]["mixBytes"], (right-left)*8)
            self.assertLess(row["cache"]["mixBytes"], rows[3]["cache"]["mixBytes"])
