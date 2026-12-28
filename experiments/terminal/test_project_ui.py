"""Integration tests for opening, reloading and repairing a local score."""
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from studio import Study, address, draw, width
from project import Project, binding, select

EXAMPLES = Path(__file__).resolve().parents[1]/"nixscore"/"examples"
OLD = EXAMPLES/"revision"/"old.nix"
NEW = OLD.with_name("new.nix")
TARGET = "keys/intro/c/pulses/hit-4"


class ProjectUITests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        self.song = self.tmp/"song.nix"

    def open(self, path, session=None):
        self.s = Study(project=path, session=session, silent=True)
        self.addCleanup(lambda: self.s.player.close())
        return self.s

    def cmd(self, op):
        for ch in ":"+op+"\r":
            self.s.action(ch)

    def test_preview_cache_across_reload_mute_and_content_change(self):
        def write(velocity):
            self.song.write_text(f'''{{lib}}: lib.project {{
              id = "cache"; title = "Cache"; bpm = 112;
              tracks.one.score = lib.line "melody" [
                ((lib.note "hit" 65 1) // {{velocity={velocity};}})
              ];
              tracks.two.score = lib.line "bass" [ (lib.note "root" 48 1) ];
            }}''')
        write(.5)
        s = self.open(self.song)
        def prepare():
            player = s.player
            if not player.temp:
                player.temp = tempfile.TemporaryDirectory(dir=self.tmp)
                self.addCleanup(player.temp.cleanup)
            path = player.prepare(s.result,s.names,s.audible())
            return sf.read(path, dtype="float32")[0]
        first = prepare()
        np.testing.assert_array_equal(prepare(),first)
        self.assertTrue(s.player.report["mixReused"])
        self.cmd("solo one")
        solo = prepare()
        self.assertFalse(s.player.report["mixReused"])
        self.assertTrue((solo != first).any())
        self.cmd("mute one")
        self.assertFalse(prepare().any())
        self.cmd("mute one")
        self.cmd("solo one")
        write(.8)
        self.cmd("reload")
        revised = prepare()
        self.assertTrue((first != revised).any())
        tracks = s.player.report["current"]["tracks"]
        self.assertEqual(tracks["one"]["reasons"], ["velocity"])
        self.assertEqual(tracks["two"]["action"], "reused")
        self.cmd("cache")
        self.assertIn("1/2 tracks reused", " ".join(s.panel.output))
        self.assertIn("velocity", " ".join(s.panel.output))
        self.assertTrue(all(width(row)==48 for row in draw(s,48,16).lines(False)))

    def test_order_preview_input_and_bypass(self):
        p = Project(EXAMPLES/"rules"/"inserted.nix")
        outro = TARGET.replace("intro", "outro")
        file = self.tmp/"manual.json"
        p.save(file,[binding(select(p.original["events"],outro),{"set":{"velocity":.5}})])
        s = self.open(p.path,file)
        self.cmd("rule soften family")
        s.action("\r")
        self.assertEqual(s.note["velocity"],.5)
        self.cmd("order soften manual-first")
        self.assertEqual(s.panel.mode,"PREVIEW",s.message)
        self.assertAlmostEqual(s.panel.start,10)
        self.assertEqual(s.panel.candidate.note["velocity"],.4)
        s.action("esc")
        self.assertEqual(s.note["velocity"],.5)
        self.cmd("order soften manual-first")
        s.action("\r")
        self.cmd("why")
        self.assertIn("manual-first"," ".join(s.panel.output))
        s.action("esc")
        for w,h in [(48,16),(80,24),(112,32)]:
            rows = list(draw(s,w,h).lines(False))
            self.assertTrue(all(width(row)==w for row in rows))
            if w >= 80:
                self.assertIn("Vel out","".join(rows))
        for key in ("i","\t","up","\r"):
            s.action(key)
        self.assertAlmostEqual(s.note["velocity"],.408)
        self.assertAlmostEqual(s.current["edit"]["set"]["velocity"],.51)
        self.cmd("bypass soften")
        s.action("\r")
        self.assertAlmostEqual(s.note["velocity"],.51)
        s.action("u")
        self.assertAlmostEqual(s.note["velocity"],.408)
        s.action("r")
        self.cmd("enable soften")
        s.action("\r")
        self.assertAlmostEqual(s.note["velocity"],.408)
        self.cmd("reload")
        self.assertAlmostEqual(s.note["velocity"],.408)
        for key in ("i","\x7f","\r"):
            s.action(key)
        self.assertAlmostEqual(s.note["velocity"],.72)

    def test_dynamic_family_preview_cancel_accept_and_freeze(self):
        def write(version):
            self.song.write_text(f'import {EXAMPLES}/rules/{version}.nix')

        write("old")
        s = self.open(self.song)
        s.action("m")  # The family command uses the cursor, not these marks.
        for _ in range(3):
            s.action("right")
        self.cmd("rule soften family")
        self.assertEqual(s.panel.mode, "PREVIEW", s.message)
        self.assertEqual(len(s.panel.output), 2)
        s.action("\r")
        self.assertEqual(len(s.layer), 2)
        write("inserted")
        self.cmd("reload")
        before = s.snapshot()
        self.assertTrue(s.result["memberships"]["soften"]["pending"])
        self.cmd("members")
        self.assertIn("added · keys/pre/c/pulses/hit-4", " ".join(s.panel.output))
        for w,h in [(48,16), (80,24)]:
            self.assertTrue(all(width(row) == w for row in draw(s,w,h).lines(False)))
        s.action("esc")
        self.cmd("refresh soften")
        self.assertEqual(s.panel.mode, "PREVIEW", s.message)
        self.assertEqual(len(s.panel.output), 1)
        self.assertEqual(len(s.panel.candidate.layer), 3)
        self.assertEqual(s.panel.start, 2)
        s.action("esc")
        self.assertEqual(s.snapshot(), before)
        self.assertFalse(s.undo)
        self.cmd("refresh soften")
        s.action("\r")
        self.assertFalse(s.result["memberships"]["soften"]["pending"])
        self.assertEqual(len(s.layer), 3)
        s.action("u")
        self.assertEqual(s.snapshot(), before)
        s.action("r")
        path = s.save(self.tmp)
        self.assertEqual(s.project.read(path), s.layer)
        self.cmd("freeze soften")
        self.assertNotIn("memberships", s.result)
        self.assertAlmostEqual(s.note["velocity"], .72)
        s.action("u")
        self.assertEqual(s.project.read(path), s.layer)

    def test_rule_preview_exception_and_reload(self):
        def write(version):
            self.song.write_text(f'import {EXAMPLES}/rules/{version}.nix')

        write("old")
        s = self.open(self.song)
        s.index = next(i for i,e in enumerate(s.events) if address(e["ref"]) == TARGET)
        self.cmd("select siblings")
        self.cmd("rule soften")
        self.assertEqual(s.panel.mode, "PREVIEW")
        self.assertAlmostEqual(s.panel.candidate.note["velocity"], .64)
        self.assertEqual(s.note["velocity"], .8)
        s.action("esc")
        self.assertFalse(s.edits())
        self.cmd("rule soften")
        s.action("\r")
        self.assertEqual(len(s.edits()), 2)
        s.action("u")
        self.assertFalse(s.edits())
        s.action("r")
        write("inserted")
        for _ in range(2):
            self.cmd("reload")
            self.assertAlmostEqual(s.note["velocity"], .72)
            self.assertEqual(len(s.edits()), 2)
            self.assertEqual(len(s.relatives()), 3)
        for key in ("i", "\t", "down", "\r"):
            s.action(key)
        self.assertAlmostEqual(s.note["velocity"], .71)
        self.cmd("rules")
        self.assertIn("0.9 → 0.72 → 0.71", " ".join(s.panel.output))
        for w,h in [(48,16), (80,24)]:
            self.assertTrue(all(width(row) == w for row in draw(s,w,h).lines(False)))
        for key in ("esc", "i", "\x7f", "\r"):
            s.action(key)
        self.assertAlmostEqual(s.note["velocity"], .72)
        self.cmd("unrule soften")
        self.assertEqual(s.note["velocity"], .9)
        s.action("u")
        saved = s.save(self.tmp)
        write("reused")
        self.cmd("reload")
        self.assertEqual(s.review, 0)
        self.assertEqual(s.note["velocity"], .9)
        self.cmd("play")
        self.assertFalse(s.player.active)
        self.cmd("candidate 1 1")
        self.cmd("retarget 1")
        self.assertFalse(s.result["issues"])
        self.assertAlmostEqual(s.note["velocity"], .72)
        self.assertEqual(len(s.project.read(saved)), 2)

    def test_cli_to_ui_to_cli(self):
        p = Project(OLD)
        selected = select(p.original["events"], TARGET)
        file = self.tmp/"first.json"
        p.save(file, [binding(selected, {"set":{"velocity":.35}})])
        s = self.open(NEW, file)
        self.assertEqual(s.review,0)
        self.assertIn("reused-path","".join(draw(s,48,16).lines(False)))
        self.cmd("play")
        self.assertFalse(s.player.active)
        self.cmd("candidate 1 1")
        self.assertEqual(address(s.current["ref"]),TARGET.replace("intro","bridge"))
        self.assertEqual(s.note["velocity"],.8)
        self.cmd("retarget 1")
        self.assertEqual(s.note["velocity"],.35)
        self.assertEqual(s.result["issues"],[])
        s.action("u")
        self.assertTrue(s.result["issues"])
        s.action("r")
        self.assertEqual(s.note["velocity"],.35)
        new = s.save(self.tmp)
        q = Project(NEW)
        result = q.resolve(q.read(new))
        self.assertEqual(result["after"]["issues"],[])
        self.assertEqual(len([e for e in result["after"]["events"] if e["edit"]]),1)
        self.cmd("drop 1")
        self.assertEqual(s.edits(),[])
        s.action("u")
        self.assertEqual(s.edits(),q.read(new))

    def write(self, pitch=69, title="Note", id="song", token="alpha"):
        self.song.write_text(f'''{{lib}}: lib.project {{
          id = "{id}"; title = "{title}"; bpm = 126;
          tracks.felt.score = lib.occurrence "{token}" (lib.line "part" [
            (lib.note "n" {pitch} 1) (lib.rest 3)
          ]);
        }}''')

    def test_reload_pitch_modes_and_rollback(self):
        self.write()
        s = self.open(self.song)
        for k in ("i","\t","\t","up","\r"):
            s.action(k)
        self.assertEqual(s.note["pitch"],70)
        self.write(72)
        self.cmd("reload")
        self.assertEqual(s.note["pitch"],73)
        self.assertFalse(s.undo)
        for k in ("i","p","\r"):
            s.action(k)
        self.write(74)
        self.cmd("reload")
        self.assertEqual(s.note["pitch"],73)
        self.assertEqual(s.current["inherited"]["pitch"],74)
        self.write(76,id="other")
        self.cmd("reload")
        self.assertIn("id changed",s.message)
        self.assertEqual(s.current["inherited"]["pitch"],74)
        self.write(76,token="beta")
        self.cmd("reload")
        self.assertIsNone(s.current["edit"])
        self.assertEqual(s.checks[0]["code"],"reused-path")
        self.assertEqual(s.note["pitch"],76)

    def test_exact_mode_and_safe_name(self):
        self.write(title="../score")
        s = self.open(self.song)
        for k in ("i", "p", "p", "\r"):
            s.action(k)
        self.assertEqual(s.edits(), [])
        self.assertFalse(s.undo)
        self.cmd("edit exact")
        s.action("\t")  # p focused pitch. Move to Pick before adjusting.
        s.action("up")
        s.action("\r")
        self.assertEqual(s.save(self.tmp).parent,self.tmp)
        self.write(70)
        self.cmd("reload")
        self.assertEqual(s.result["issues"][0]["code"],"changed-snapshot")
        self.cmd("retarget 1 follow")
        self.assertEqual(s.note["params"]["pick"],.245)
        self.assertEqual(s.edits()[0]["mode"],"follow")

    def test_long_track_list_and_windows(self):
        self.song.write_text('''{lib}: lib.project {
          id = "many"; title = "A very long title in a narrow window"; bpm = 108;
          tracks = builtins.listToAttrs (builtins.genList (i: {
            name = "voice-${toString i}";
            value.score = lib.line "p" [ (lib.note "x" (i+50) 2) ];
          }) 24);
        }''')
        s = self.open(self.song)
        self.assertEqual(len(s.tracks),24)
        s.action("up")
        for w,h in ((48,16),(80,24),(112,32)):
            for tab in range(4):
                s.tab = tab
                c = draw(s,w,h)
                self.assertTrue(all(width(line)==w for line in c.lines(False)))
                if tab in (0,3):
                    self.assertIn(("track",s.name),c.hits.values())
