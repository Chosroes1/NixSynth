import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from evaluate import ROOT
from lab import address, changes, load_study

HIT = "c/high/lights/hit"


def run_lab(*args, status=0):
    result = subprocess.run([sys.executable, "-B", str(ROOT / "lab.py"), "--json", *args],
                            capture_output=True, text=True)
    if result.returncode != status:
        raise AssertionError(result.stderr or result.stdout)
    return json.loads(result.stdout)


class SessionTests(unittest.TestCase):
    def test_trace_and_diff(self):
        event = run_lab("trace", HIT)
        self.assertEqual(len(event["related"]), 4)
        self.assertEqual(address(event["ref"]), HIT)
        self.assertEqual(run_lab("diff"), [{"ref": event["ref"], "changes": changes(event)}])

    def test_escape(self):
        self.assertEqual(address(dict(path=["A/B", "%"], pattern="a", event="b")), "A%2FB/%25/a/b")

    def test_order(self):
        events = run_lab("inspect")["events"]
        self.assertEqual(len(events), 36)
        self.assertEqual(address(events[18]["ref"]), HIT)

    def test_save_reopen_undo(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "edits.json"
            edits = run_lab("edits")
            path.write_text(json.dumps(edits))
            self.assertEqual(load_study(path), load_study(None))
            path.write_text("[]")
            self.assertEqual(run_lab("--session", path, "diff"), [])
            edits[0]["ref"]["event"] = "gone"
            path.write_text(json.dumps(edits))
            blocked = run_lab("--session", path, "render", temp, status=1)
            self.assertEqual(blocked["issues"][0]["code"], "missing-target")
            self.assertFalse(list(Path(temp).glob("*.wav")))

    def test_pitch_shift_mute(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "edits.json"
            edits = run_lab("edits")
            edits[0].update(transpose=1, shift={"num": -1, "den": 3}, mute=True)
            path.write_text(json.dumps(edits))
            result, = run_lab("--session", path, "diff")
            self.assertEqual(result["changes"]["pitch"], [69, 70])
            self.assertEqual(result["changes"]["at"][1], {"num": 23, "den": 3})
            self.assertTrue(result["changes"]["mute"][1])

    def test_direct_edit_save_and_reset(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "session.json"
            edit, = run_lab("edit", HIT, "--transpose", "1", "--shift=-1/3", "--save", path)
            self.assertEqual(edit["transpose"], 1)
            self.assertEqual(edit["shift"], {"num": -1, "den": 3})
            self.assertNotIn("set", edit)
            self.assertEqual(json.loads(path.read_text()), [edit])
            self.assertEqual(run_lab("--session", path, "reset", HIT), [])
            refused = subprocess.run([sys.executable, "-B", str(ROOT / "lab.py"),
                                      "reset", HIT, "--save", path], capture_output=True)
            self.assertEqual(refused.returncode, 2)
            self.assertEqual(refused.stdout, b"")
            self.assertEqual(json.loads(path.read_text()), [edit])

    def test_keep_unrelated_and_reject_bad_timing(self):
        edits = run_lab("edit", "a/low/wood/low", "--mute")
        self.assertEqual(len(edits), 2)
        conflict = run_lab("edit", "a/high/lights/hit", "--shift=-1/3", status=1)
        self.assertEqual(conflict["issues"][0]["code"], "negative-onset")

    def test_check_instrument_parameters(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.json"
            edits = run_lab("edits")
            edits[0]["set"]["params"] = {"pcik": 0.3}
            path.write_text(json.dumps(edits))
            invalid = run_lab("--session", path, "check", status=1)
            self.assertEqual(invalid["issues"][0]["code"], "unplayable")
            self.assertEqual(run_lab("check"), {"events": 36, "edits": 1, "issues": []})

    def test_duplicate_field_is_not_silently_replaced(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "ambiguous.json"
            path.write_text('[{"ref": {}, "ref": {}}]')
            with self.assertRaises(ValueError):
                load_study(path)
