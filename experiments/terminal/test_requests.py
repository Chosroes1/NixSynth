"""Control exactly when a render can finish, independent of machine speed."""
from contextlib import contextmanager
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import Mock, patch

from studio import Study


@contextmanager
def hold_first(player):
    started, release = Event(), Event()
    original = player.stems.prepare
    calls = []

    def prepare(result, *args, **kwargs):
        calls.append(result)
        if len(calls) == 1:
            started.set()
            if not release.wait(10):
                raise TimeoutError("Test did not release renderer")
        return original(result, *args, **kwargs)

    with patch.object(player.stems, "prepare", prepare):
        try:
            yield started, release, calls
        finally:
            release.set()


class RequestTests(unittest.TestCase):
    def setUp(self):
        song = Path(__file__).resolve().parents[1]/"nixscore/examples/sketch.nix"
        self.s = Study(project=song, silent=True)
        self.addCleanup(lambda: self.s.player.close())
        self.p = self.s.player

    def test_cancel_preview_while_rendering(self):
        s, p = self.s, self.p
        p.at = 5.
        s.execute("tool soften")
        with hold_first(p) as (started, release, _):
            s.action("b")
            job = p.job
            self.assertTrue(started.wait(5))
            s.action("esc")
            release.set()
            job.result(timeout=5)
        s.tick()
        self.assertFalse(p.active)
        self.assertEqual(p.at, 5.)
        self.assertIsNone(p.report, "cancelled render replaced the displayed report")
        self.assertEqual(s.edits(), [])

    def test_latest_request_wins(self):
        s, p = self.s, self.p
        s.execute("tool soften")
        with hold_first(p) as (started, release, calls):
            s.action("a")
            self.assertTrue(started.wait(5))
            s.action("b")
            queued = p.job
            s.action("a")
            self.assertTrue(queued.cancelled())
            self.assertEqual(len(calls), 1)
            release.set()
            p.job.result(timeout=5)
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(result is s.result for result in calls))
        self.assertIsNone(p.report)
        process = Mock()
        process.poll.return_value = None
        process.stdout.read.return_value = b""
        with patch("transport.subprocess.Popen", return_value=process) as spawn, \
                patch("transport.os.set_blocking"):
            s.tick()
            s.tick()
        spawn.assert_called_once()
        self.assertIn("--start=0.000000", spawn.call_args.args[0])
        self.assertIs(p.cache[0], s.result)
        self.assertIsNotNone(p.report["partner"])
        self.assertEqual(s.panel.listening, "A")

    def test_pause_preserves_previous_report(self):
        s, p = self.s, self.p
        previous = p.report = {"previous": True}
        with hold_first(p) as (started, release, _):
            s.action(" ")
            job = p.job
            self.assertTrue(started.wait(5))
            s.action(" ")
            release.set()
            job.result(timeout=5)
        self.assertIs(p.report, previous)
        self.assertFalse(p.active)

    def test_reload_and_close_discard_uncollected_results(self):
        s = self.s
        for action in ("reload", "close"):
            p = s.player
            p.play(s)
            path = Path(p.temp.name)
            p.job.result(timeout=5)
            if action == "reload":
                s.reload()
                self.assertIsNot(p, s.player)
            else:
                p.close()
            self.assertFalse(path.exists())
            self.assertFalse(p.active)
            self.assertIsNone(p.report)
            self.assertFalse(s.player.active)

    def test_failure_and_retry(self):
        s, p = self.s, self.p
        with patch.object(p.stems, "prepare", side_effect=ValueError("failed")):
            p.play(s)
            self.assertIsInstance(p.job.exception(timeout=5), ValueError)
            s.tick()
        self.assertEqual(s.message, "failed")
        self.assertFalse(p.active)
        s.action(" ")
        p.job.result(timeout=5)
        self.assertIs(p.cache[0], s.result)
        self.assertFalse(s.message)
