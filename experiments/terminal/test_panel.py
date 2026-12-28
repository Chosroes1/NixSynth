import os
from pathlib import Path
import shutil
import time
import unittest
from unittest.mock import patch

from studio import Study, draw, width
from terminal_io import commands, edit

EXAMPLES = Path(__file__).resolve().parents[1]/"nixscore"/"examples"


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.s = Study(project=EXAMPLES/"sketch.nix", silent=True)
        self.addCleanup(self.s.player.close)

    def cmd(self, text):
        for key in ":" + text + "\r":
            self.s.action(key)

    def test_marks_and_commit(self):
        s = self.s
        self.cmd("select siblings")
        self.assertEqual(len(s.marks), 3)
        self.cmd("nix")
        s.action(("paste", "apply (n: {\n pitch = n.pitch + 2;\n})"))
        s.action("\r")
        self.assertEqual(s.panel.mode, "NIX")
        s.action("\x07")
        self.assertEqual(s.panel.mode, "PREVIEW")
        for w,h in [(48,16), (80,24), (113,32)]:
            rows = list(draw(s,w,h).lines(False))
            self.assertTrue(all(width(row) == w for row in rows))
            self.assertIn("62 → 64", "".join(rows))
        s.action("\x13")
        self.assertEqual(s.edits(), [])
        s.action("esc")
        self.assertFalse(s.undo)
        self.cmd("nix")
        s.action("\x07")
        s.action("\r")
        self.assertEqual(len(s.edits()), 3)
        self.assertEqual(s.note["pitch"], 64)
        s.action("u")
        self.assertEqual(s.edits(), [])
        s.action("r")
        self.assertEqual(len(s.edits()), 3)
        self.cmd("select clear")
        s.action("m")
        self.assertEqual(s.marks, {"bells/a/water/rise"})

    def test_preview_audition_range(self):
        self.cmd("select all")
        self.cmd('nix apply (n: if n.occurrence == "c" then { velocity = 0.2; } else {})')
        self.s.action("\x07")
        self.assertEqual(self.s.panel.start, 7.75)
        self.assertEqual(len(self.s.panel.output), 4)

    def test_source_and_editor(self):
        s = self.s
        self.cmd("source")
        self.assertTrue(any('"rise"' in row for row in s.panel.output))
        s.action("esc")
        line = s.project.sources["bells/a/water/left"]["line"]
        self.cmd(f"line {line}")
        self.assertEqual(len(s.marks), 6)
        self.cmd("editor")
        with patch.dict(os.environ, VISUAL="vim -f"), patch("terminal_io.leave"), \
                patch("terminal_io.enter") as enter, patch("terminal_io.subprocess.run") as run:
            run.return_value.returncode = 0
            edit(s, 0, None)
            run.assert_called_once_with(["vim", "-f", "+"+str(line), str(s.project.path)])
            enter.assert_called_once()
        self.assertIn(":reload", s.message)
        self.cmd("reload")
        self.assertEqual(s.marks, set())

    def test_error_and_input(self):
        s = self.s
        self.cmd("nix")
        s.action(("paste", "throw \"错误\""))
        s.action("\x07")
        self.assertIn("错误", "".join(s.panel.output))
        self.assertFalse(s.undo)
        s.action("\x0c")
        s.action(("paste", "selected.pith"))
        s.action("left")
        s.action("c")
        s.action("\x07")
        self.assertEqual(s.panel.output, ["62"])
        self.assertEqual(list(commands("和".encode()[:-1])), [])
        self.assertEqual(list(commands("和".encode())), [("和",3)])
        self.assertEqual(list(commands(b"\x1b[5~\x1b[6~")), [("pgup",4), ("pgdn",4)])

    @unittest.skipUnless(shutil.which("mpv"), "mpv unavailable")
    def test_audition(self):
        s = self.s
        s.player.at = 5.
        self.cmd("tool soften")
        first_gain = None
        for key in ("a", "b"):
            s.action(key)
            deadline = time.monotonic()+8
            while s.player.at < .1 and time.monotonic() < deadline:
                s.tick()
                time.sleep(.03)
            self.assertTrue(s.player.active, s.message)
            self.assertGreater(s.player.at, .09)
            self.assertIs(s.player.cache[0], s.result if key == "a" else s.panel.candidate.result)
            report = s.player.report
            self.assertIsNotNone(report["partner"])
            if key == "a":
                first_gain = report["gain"]
            else:
                self.assertEqual(first_gain,report["gain"])
                self.assertEqual(report["current"]["tracks"]["bells"]["synthesized"],0)
        s.action("esc")
        self.assertFalse(s.player.active)
        self.assertEqual(s.player.at, 5.)
        self.assertEqual(s.edits(), [])
