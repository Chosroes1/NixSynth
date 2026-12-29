"""Clock interoperability, saved edits and exports for the timeline experiment."""
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest

import mido
import numpy as np

from bench_timeline import export_session, query, run
from midi_export import performance
from pluck import RATE, bounds, frame, render
from tempo_map import TempoMap


def point(at, bpm):
    period = Fraction(60000000, bpm)
    return dict(at=at, bpm=bpm, tempo=dict(num=period.numerator, den=period.denominator))


class TimelineTests(unittest.TestCase):
    def test_edits_and_exports(self):
        with tempfile.TemporaryDirectory() as path:
            directory = Path(path)
            versions = run(directory)["versions"]
            self.assertEqual(versions["fixed"]["wav"], versions["original"]["wav"])
            self.assertEqual(versions["fixed"]["stem"]["synthesized"], 0)
            self.assertEqual(versions["follow"]["stem"]["window"][0], 3*RATE)
            self.assertEqual(versions["follow"]["automation"], [0, 198450, 374850])
            self.assertEqual(versions["fixed"]["automation"], [0, 176400, 352800])
            for name, marker in (("fixed", 8), ("follow", 7)):
                midi = mido.MidiFile(directory / f"{name}.mid")
                changes, tick = [], 0
                for msg in midi.tracks[0]:
                    tick += msg.time
                    if msg.type == "set_tempo":
                        changes.append((tick, msg.tempo))
                    elif msg.type == "time_signature":
                        changes.append((tick, msg.numerator, msg.denominator))
                self.assertEqual(changes, [(0, 500000), (0, 4, 4), (1920, 3, 4), (marker*480, 1000000)])
                self.assertEqual(tick, 12*480)
                self.assertIn("meter grouping", versions[name]["midi"]["omitted"])

    def test_constant_tempo_equivalence(self):
        study = query(session=query()["original"])
        speeds = [point(0, 104)]
        clock = TempoMap(speeds)
        np.testing.assert_array_equal(render(study["after"], clock), render(study["after"], 104))
        self.assertEqual(clock.seconds(13), Fraction(15, 2))
        study["timeline"]["speeds"] = speeds
        _, report = performance(study)
        self.assertEqual(report["tempos"], [dict(tick=0, micros=576923, rounded=True)])

    def test_position_and_tail(self):
        clock = TempoMap([point(0, 120), point(7, 60), point(10, 104)])
        for n in range(360):
            q = Fraction(n, 13)
            self.assertEqual(clock.position(clock.seconds(q)), q)
            i = frame(q, clock)
            self.assertEqual(frame(clock.position(Fraction(i, RATE)), clock), i)
        self.assertEqual(frame(Fraction(27, 4), clock), 148838)
        current = query(session=query()["follow"])
        note, = [e["effective"] for e in current["after"]["events"] if e["edit"]]
        self.assertEqual(bounds(note, clock), (132300, 242550, 255780))
        self.assertEqual(bounds(note, 120), (132300, 198450, 211680))

    def test_invalid_clocks(self):
        for bad in ([], [point(1, 120)], [point(0, -1)], [point(0, 60)]*2,
                    [dict(point(0, 120), tempo=500001)]):
            with self.assertRaises(ValueError):
                TempoMap(bad)
        clock = TempoMap([point(0, 120)])
        for operation in (clock.seconds, clock.position):
            with self.assertRaises(ValueError):
                operation(-1)

    def test_conflict_blocks_render(self):
        session = query()["follow"]
        session["tempos"]["slow"] = dict(before=dict(position=dict(bar=3), bpm=60),
                                         after=dict(position=dict(bar=2, beat=4), bpm=60))
        with self.assertRaisesRegex(ValueError, "missing-beat"):
            query(session=session)

    def test_custom_draft_and_replay(self):
        draft = dict(meters=dict(turn=dict(bar=2, denominator=8, groups=[2, 2, 3])),
                     tempos=dict(slow=dict(position=dict(bar=3), bpm=90)))
        review = query(preview=True, draft=draft)
        self.assertFalse(review["issues"])
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            result = export_session(directory, review["session"])
            saved = json.loads((directory / "session.json").read_bytes())
            self.assertEqual(review, query(preview=True, session=saved))
            self.assertEqual(result["midi"]["tempos"][1], dict(tick=3600, micros=666667, rounded=True))
            meter = mido.MidiFile(directory / "preview.mid").tracks[0][3]
            self.assertEqual((meter.numerator, meter.denominator), (7, 8))
        draft["tempos"]["slow"]["position"] = dict(num=3, den=7)
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            result = export_session(directory, query(preview=True, draft=draft)["session"])
            self.assertIn("PPQ", result["midi"]["skipped"])
            self.assertTrue((directory / "preview.wav").is_file())
            self.assertFalse((directory / "preview.mid").exists())

    def test_draft_errors(self):
        with self.assertRaisesRegex(ValueError, "patch"):
            query(preview=True, draft=dict(other={}))
        report = query(preview=True, draft=dict(tempos=dict(start=None)))
        self.assertIsNone(report["session"])
        self.assertEqual(report["issues"][0]["code"], "missing-first-tempo")

    def test_midi_limits(self):
        study = query(session=query()["follow"])
        timeline = study["timeline"]
        signature = timeline["signatures"][-1]
        signature["denominator"] = 3
        with self.assertRaisesRegex(ValueError, "meter"):
            performance(study)
        signature["denominator"] = 4
        timeline["speeds"][-1]["at"] = dict(num=1, den=7)
        with self.assertRaisesRegex(ValueError, "PPQ"):
            performance(study)
        timeline["speeds"] = [point(0, 1)]
        with self.assertRaisesRegex(ValueError, "tempo|Tempo"):
            performance(study)
