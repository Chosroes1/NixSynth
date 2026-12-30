"""Read-only queries on existing projects by ChatGPT (Codex)."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest

from evaluate import ROOT
from lab import address, beat
from project import Project, binding, select
from selection import describe_member, select_notes
from test_project import command, FROM, NEW, OLD

SKETCH = ROOT / "examples/sketch.nix"
LEFT = "bells/a/water/left"
RIGHT = "bells/a/water/right"


class SelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = Project(SKETCH)

    def test_chord_unison_keeps_both_addresses_and_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / "unison.json"
            command(SKETCH, "edit", RIGHT, "--pitch", "65", "--mute", "--save", session)
            original = session.read_bytes()
            args = [SKETCH, "--session", session, "select"]
            result = command(*args, "--chord", RIGHT)
            self.assertEqual(result["count"], 2)
            self.assertEqual([(m["target"], m["pitch"], m["muted"]) for m in result["members"]],
                             [(LEFT, 65, False), (RIGHT, 65, True)])
            self.assertEqual(command(*args, "--at", "2/2")["members"], result["members"])
            self.assertEqual(session.read_bytes(), original)
            self.assertEqual(list(session.parent.iterdir()), [session])

    def test_range_after_shift_uses_exact_onsets_only(self):
        events = self.project.original["events"]
        change = binding(select(events, LEFT), {"shift": {"num": 1, "den": 3}})
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / "shift.json"
            self.project.save(session, [change])
            result = command(SKETCH, "--session", session, "select", "--range", "8/6", "2",
                             "--track", "bells", "--occurrence", "a", "--pattern", "water")
        member, = result["members"]
        self.assertEqual(member["target"], LEFT)
        self.assertEqual(beat(member["inheritedAt"]), 1)
        self.assertEqual(beat(member["at"]), Fraction(4, 3))
        self.assertEqual(result["query"]["range"]["start"], {"num": 4, "den": 3})
        self.assertEqual(select_notes(events, at=1 + Fraction(1, 2**54))[1], [])

    def test_generator_family_and_coordinates(self):
        result = command(OLD, "select", "--family", FROM, "--identity", "ordinal")
        self.assertEqual(result["query"]["family"],
                         dict(track="keys", pattern="pulses", event="hit-4", target=FROM))
        first, last = result["members"]
        self.assertEqual([first["occurrence"], last["occurrence"]], ["first", "last"])
        self.assertEqual(first["target"], FROM)
        self.assertEqual(last["identity"]["point"]["ordinal"], 4)
        self.assertEqual(beat(last["identity"]["point"]["at"]), Fraction(9, 4))
        self.assertEqual(beat(last["at"]), Fraction(25, 4))
        self.assertEqual(address(last["ref"]), last["target"])

    def test_snapshot_is_unchanged_and_family_is_track_local(self):
        events = deepcopy(self.project.original["events"])
        other = deepcopy(select(events, LEFT))
        other["ref"]["path"][0] = "echo/2"
        for key in ("effective", "inherited"):
            other[key]["track"] = "echo"
            other[key].pop("occurrence")
        events.append(other)
        before = deepcopy(events)
        _, chord = select_notes(events, chord=LEFT)
        self.assertEqual(len(chord), 3)
        self.assertEqual(select_notes(events[::-1], at=1)[1], chord)
        _, family = select_notes(events, family=LEFT, span=(0, 9))
        self.assertEqual([e["effective"]["pitch"] for e in family], [65, 70])
        _, single = select_notes(events, track="echo", identity="unverified")
        self.assertEqual(describe_member(single[0])["target"], "echo%2F2/a/water/left")
        self.assertEqual(select_notes(events, pattern="other")[1], [])
        self.assertEqual(len(select_notes(events, occurrence="b", identity="named")[1]), 4)
        self.assertEqual(events, before)

    def test_conflict_remains_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / "old.json"
            command(OLD, "edit", FROM, "--mute", "--save", session)
            report = command(NEW, "--session", session, "select", "--family", FROM, status=1)
            self.assertEqual(report["issues"][0]["code"], "reused-path")
            self.assertEqual(report["members"][0]["occurrence"], "replacement")
            self.assertFalse(report["members"][0]["muted"])

    def test_empty_result_and_invalid_requests(self):
        report = command(SKETCH, "select", "--at", "1/3")
        self.assertEqual((report["count"], report["members"]), (0, []))
        for args in [(), ("--range", "1", "1"), ("--at", "1/0"), ("--family", "missing"),
                     ("--chord", LEFT, "--at", "1"), ("--at", "-1")]:
            with self.subTest(args=args):
                self.assertTrue(command(SKETCH, "select", *args, status=2))
