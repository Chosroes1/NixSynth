"""Cross-version editing and real file round trips for the second experiment."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import mido
import numpy as np
import soundfile as sf

from evaluate import ROOT
from lab import changes
from listen import bundle
from midi_export import write_midi
from pluck import RATE, bounds, compare, plan, render, render_pair
from project import Project, binding, repair, select


OLD = ROOT / "examples/revision/old.nix"
NEW = OLD.with_name("new.nix")
FROM = "keys/intro/c/pulses/hit-4"
TO = "keys/bridge/c/pulses/hit-4"


def command(*args, status=0):
    call = subprocess.run([sys.executable, "-B", str(ROOT/"workbench.py"), *map(str, args)],
                          text=True, capture_output=True)
    if call.returncode != status:
        raise AssertionError((args, call.returncode, call.stderr, call.stdout[:400]))
    return json.loads(call.stdout) if status != 2 else call.stderr


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.old = self.tmp / "old.json"
        self.fixed = self.tmp / "fixed.json"

    def test_tempo_change_can_invalidate_a_saved_duration_without_changing_notes(self):
        path = self.tmp / "slow.nix"
        source = """{lib}: lib.project {
          id = "slow"; title = "Slow"; bpm = 120;
          tracks.main.score = lib.line "test" [
            (lib.chord { a = { pitch = 69; touch = lib.touch { hold = 2; }; }; b = 62; } 54)
          ];
        }"""
        path.write_text(source)
        other = self.tmp / "other.json"
        command(path, "edit", "main/test/b", "--velocity", ".3", "--save", other)
        command(path, "--session", other, "gesture", "main/test/a", "gate=58", "--save", self.old)
        saved = self.old.read_bytes()
        args = [path, "--session", self.old]
        command(*args, "check")
        path.write_text(source.replace("120", "110"))
        command(path, "check")
        rows = {row["target"]: row for row in command(*args, "review", status=1)}
        bad = rows["main/test/a"]
        self.assertEqual(bad["code"], "unplayable-edit")
        self.assertIn("60 s", bad["detail"])
        self.assertIsNone(bad["effective"])
        self.assertEqual(rows["main/test/b"]["effective"]["velocity"], .3)
        for op in ("render", "midi"):
            output = self.tmp / op
            self.assertTrue(command(*args, op, output, status=1)["issues"])
            self.assertFalse(output.exists())
        command(*args, "drop", "main/test/a", "--save", self.fixed)
        self.assertEqual(command(path, "--session", self.fixed, "check")["changes"], 1)
        self.assertEqual(self.old.read_bytes(), saved)
        path.write_text(source)
        command(*args, "check")

    def test_command_round_trip(self):
        command(OLD, "edit", FROM, "--velocity", ".35", "--save", self.old)
        original = self.old.read_bytes()
        args = [NEW, "--session", self.old]
        row, = command(*args, "review", status=1)
        self.assertEqual(row["code"], "reused-path")
        self.assertEqual(row["destinations"], [TO])
        self.assertEqual(row["direct"]["inherited"]["occurrence"], "replacement")
        self.assertIsNone(row["effective"])
        for op in ("compare", "render", "midi"):
            output = self.tmp / op
            self.assertTrue(command(*args, op, output, status=1)["issues"])
            self.assertFalse(output.exists())
        command(*args, "retarget", FROM, TO, "--save", self.fixed)
        args = [NEW, "--session", self.fixed]
        self.assertEqual(command(*args, "diff"), [{"target": TO, "changes": {"velocity":[.8,.35]}}])
        self.assertEqual(command(*args, "trace", TO)["effective"]["velocity"], .35)
        command(*args, "drop", TO, "--save", self.old, status=2)
        self.assertEqual(self.old.read_bytes(), original)
        target = self.tmp / "clean.json"
        command(*args, "drop", TO, "--save", target)
        self.assertEqual(command(NEW, "--session", target, "diff"), [])

    def test_audio_repair(self):
        old, new = Project(OLD), Project(NEW)
        e = select(old.original["events"], FROM)
        layer = [binding(e, {"set": {"velocity": .35}})]
        unresolved = new.resolve(layer)
        self.assertFalse(any(e["edit"] for e in unresolved["after"]["events"]))
        with self.assertRaises(ValueError):
            render(unresolved["after"], new.bpm)
        target = select(new.original["events"], TO)
        fixed = repair(layer, 0, target)
        new.save(self.fixed, fixed)
        a = new.resolve(fixed)
        b = Project(NEW).resolve(new.read(self.fixed))
        self.assertEqual(a,b)
        self.assertEqual([changes(e) for e in b["after"]["events"] if e["edit"]],
                         [{"velocity":[.8,.35]}])
        stats = compare(a, self.tmp)
        self.assertEqual(stats, compare(b, self.tmp))
        self.assertEqual(stats["reusedVoices"], 20)
        start, off, end = bounds(target["effective"], new.bpm)
        original, edited, delta = (sf.read(self.tmp/f"{name}.wav")[0] for name in ("A","B","B-minus-A"))
        np.testing.assert_allclose(edited-original,delta,atol=2**-23,rtol=0)
        self.assertFalse(delta[:start].any())
        self.assertTrue(delta[off:end].any())
        self.assertFalse(delta[end:].any())
        self.assertTrue(start <= stats["firstChangedFrame"] < stats["lastChangedFrame"] < end)
        page = bundle(self.tmp, b)
        self.assertTrue(page.is_file())
        if shutil.which("node"):
            subprocess.run(["node", ROOT/"tests/listen.cjs", self.tmp, TO],
                           check=True, stdout=subprocess.PIPE)

    def test_destination_and_session_protection(self):
        p = Project(OLD)
        layer = [binding(e, {"transpose": 1}) for e in p.original["events"][:2]]
        with self.assertRaises(ValueError):
            repair(layer, 0, p.original["events"][1])
        p.save(self.old, layer)
        with self.assertRaises(ValueError):
            Project(ROOT/"examples/piece.nix").read(self.old)
        for content in ("[]", '{"format":"a","format":"b"}'):
            self.fixed.write_text(content)
            with self.assertRaises(ValueError):
                p.read(self.fixed)
        with self.assertRaises(ValueError):
            p.resolve([layer[0],layer[0]])
        layer[0]["basis"]["ref"] = layer[1]["edit"]["ref"]
        with self.assertRaises(ValueError):
            p.resolve(layer)

    def test_preserve_fields_and_pitch_intent(self):
        command(OLD,"edit",FROM,"--pick",".2","--transpose","1","--save",self.old)
        command(OLD,"--session",self.old,"edit",FROM,"--pitch","60","--save",self.fixed)
        saved, = Project(OLD).read(self.fixed)
        self.assertEqual(saved["edit"]["set"],{"pitch":60,"params":{"pick":.2}})
        self.assertNotIn("transpose", saved["edit"])

    def test_free_form_and_escaped_path(self):
        path = self.tmp / "my score 'x'.nix"
        path.write_text('''{ lib }: {
          title = "Tiny"; bpm = 120;
          score = lib.line "a/b" [
            (lib.chord { one = 60; two = 60; } lib.third)
            (lib.rest lib.third)
          ];
        }''')
        p = Project(path)
        self.assertEqual(p.tracks, ["a/b"])
        e = select(p.original["events"], "a%2Fb/two")
        result = p.resolve([binding(e, {"transpose":2})])
        self.assertEqual([n["effective"]["pitch"] for n in result["after"]["events"]],[60,62])
        bad = self.tmp / "bad.json"
        command(path,"edit","a%2Fb/two","--pick","1.4","--save",bad,status=2)
        self.assertFalse(bad.exists())

    def test_out_of_range_after_rebase_and_empty_score(self):
        path = self.tmp/"range.nix"
        def build(cell):
            path.write_text(f'''{{lib}}: lib.project {{
              id = "range"; title = "Range"; bpm = 108;
              tracks.flute.score = lib.occurrence "one" (lib.line "line" [ {cell} ]);
            }}''')
            return Project(path)
        a = build('(lib.note "hit" 126 1)')
        layer = [binding(a.original["events"][0], {"transpose": 1})]
        self.assertEqual(a.resolve(layer)["after"]["events"][0]["effective"]["pitch"],127)
        b = build('(lib.note "hit" 127 1)')
        r = b.resolve(layer)
        self.assertEqual(r["checks"][0]["code"], "unplayable-edit")
        self.assertIsNone(r["after"]["events"][0]["edit"])
        c = build('(lib.rest 1)')
        self.assertEqual(c.resolve(layer)["checks"][0]["code"],"missing-target")
        self.assertEqual(c.resolve(repair(layer,0))["after"]["issues"],[])

    def test_estuary(self):
        p = Project(ROOT/"examples/estuary/song.nix")
        study = p.resolve([])
        self.assertEqual(len(p.tracks),8)
        self.assertEqual(len(p.original["events"]),455)
        self.assertEqual(p.original["length"],{"num":64,"den":1})
        voices, frames = plan(p.original, p.bpm)
        self.assertTrue(36*RATE < frames < 39*RATE)
        for track in p.tracks:
            voice = next(v for v in voices if v.note["track"] == track)
            sound = voice.sound()
            self.assertTrue(np.isfinite(sound).all() and np.max(abs(sound)) > .01)
            np.testing.assert_array_equal(sound,voice.sound())
        dest = self.tmp / "Estuary.mid"
        self.assertEqual(write_midi(study,dest)["notes"],455)
        self.assertEqual(len(mido.MidiFile(dest).tracks),9)

    def test_engine_is_a_dependency(self):
        p = Project(OLD)
        event = p.original["events"][0]
        base = dict(p.original, events=[event])
        reed = dict(event,effective=dict(event["effective"],engine="reed"))
        changed = dict(base,events=[reed])
        a,b,reused = render_pair(dict(before=base,after=changed,bpm=p.bpm))
        self.assertEqual(reused,0)
        self.assertFalse(np.array_equal(a,b))
        np.testing.assert_array_equal(b,render(changed,p.bpm))

    def test_project_waveform(self):
        p = Project(ROOT/"examples/cycle.nix")
        voices, _ = plan(p.original, p.bpm)
        voice = next(v for v in voices if v.note["pitch"] == 57)
        cycle = voice.note["params"]["cycle"]
        self.assertEqual((len(cycle), min(cycle), max(cycle)), (64, -1, 1))
        spectrum = abs(np.fft.rfft(voice.sound()[:,0], n=RATE))
        self.assertLessEqual(abs(np.argmax(spectrum)-220),1)
        self.assertGreater(spectrum[440], .1*spectrum[220])
        bad = dict(voice.note, params=dict(voice.note["params"], cycle=[0]*64))
        with self.assertRaises(ValueError):
            plan(dict(p.original,events=[dict(p.original["events"][0],effective=bad)]),p.bpm)
