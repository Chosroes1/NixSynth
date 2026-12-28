"""Exercise the raw terminal loop with a local PTY and a recording editor."""
import os
from pathlib import Path
import re
import select
import shlex
import subprocess
import sys
import tempfile
import time
import unittest


@unittest.skipUnless(os.name == "posix", "POSIX terminal required")
class TerminalLoopTests(unittest.TestCase):
    def test_completion_notification_and_late_cancel(self):
        from concurrent.futures import Future
        from types import SimpleNamespace
        from terminal_io import PlaybackWakeup

        read, write = os.pipe()
        self.addCleanup(os.close, read)
        self.addCleanup(os.close, write)
        wake = PlaybackWakeup()
        p = SimpleNamespace(job=Future(), player=None, queued=None)
        try:
            # Keep one key pending so these waits never depend on a timeout.
            os.write(write, b"a")
            self.assertTrue(wake.wait(read, p))
            self.assertTrue(wake.wait(read, p))
            p.job.set_result("finished")
            self.assertEqual(select.select([wake.reader], [], [], 0)[0], [wake.reader])
            self.assertEqual(os.read(wake.reader, 100), b".")
            p.job = Future()
            p.job.set_result("already finished")
            self.assertTrue(wake.wait(read, p))
            self.assertFalse(select.select([wake.reader], [], [], 0)[0])
            p.job = Future()
            self.assertTrue(wake.wait(read, p))
        finally:
            wake.close()
        with self.assertNoLogs("concurrent.futures", "ERROR"):
            p.job.cancel()

    def test_paste_resize_and_editor(self):
        import pty
        import termios

        root = Path(__file__).resolve().parent
        project = root.parent/"nixscore/examples/glass.nix"
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        saved = termios.tcgetattr(slave)
        termios.tcsetwinsize(slave, (24,80))
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp)/"file"
            editor = Path(tmp)/"editor.py"
            editor.write_text("import sys, pathlib\npathlib.Path(sys.argv[1]).write_text(sys.argv[2])\n")
            env = dict(os.environ, VISUAL=shlex.join([sys.executable, str(editor), str(record)]))
            process = subprocess.Popen([sys.executable, "-B", str(root/"studio.py"),
                                        "--project", str(project), "--silent"], env=env,
                                       stdin=slave, stdout=slave, stderr=slave)

            def expect(marker, keys=""):
                if keys:
                    os.write(master, keys.encode())
                buf = bytearray()
                deadline = time.monotonic()+8
                while time.monotonic() < deadline:
                    if select.select([master], [], [], .1)[0]:
                        buf.extend(os.read(master, 65536))
                        shown = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", buf.decode(errors="replace"))
                        if marker in shown:
                            return
                    if process.poll() is not None:
                        break
                self.fail((marker, buf[-600:]))

            try:
                expect("Glass")
                expect("3 marked", ":select siblings\r")
                expect("NIX", ":nix\r")
                expect("升调", "\x1b[200~# 升调\r\x07:q!\r\x1b[201~")
                expect("selected.pitch", "\x0c")
                expect("PREVIEW", "\x1b[200~apply (n: {\r pitch = n.pitch + 2;\r})\x1b[201~\x07")
                termios.tcsetwinsize(slave, (16,48))
                expect("62 → 64")
                expect("Applied 3", "\r")
                expect("NORMAL", "u")
                expect("Editor closed", ":editor\r")
                self.assertEqual(record.read_text(), str(project.with_name("sketch.nix")))
                expect("Editor closed", ":editor entry\r")
                self.assertEqual(record.read_text(), str(project))
                os.write(master, b":q\r")
                self.assertEqual(process.wait(timeout=5), 0)
                self.assertEqual(termios.tcgetattr(slave), saved)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
