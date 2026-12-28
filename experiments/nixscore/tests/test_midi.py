from io import BytesIO
import unittest

import mido
from mido import Message, MetaMessage, MidiTrack
from mido.midifiles.meta import UnknownMetaMessage

import midi_check as bridge
from check_performance_midi import check as check_performance


def fixture():
    track = MidiTrack([
        MetaMessage("track_name", name="test\x00\xff"),
        MetaMessage("midi_port", port=3),
        MetaMessage("set_tempo", tempo=432100),
        MetaMessage("time_signature", numerator=5, denominator=8),
        Message("program_change", channel=1, program=7),
        Message("note_on", channel=1, note=60, velocity=88),
        Message("note_on", channel=1, note=60, velocity=127),
        Message("control_change", channel=1, control=64, value=127, time=1),
        Message("pitchwheel", channel=1, pitch=-12),
        Message("note_on", channel=1, note=60, velocity=0, time=2),
        Message("note_off", channel=1, note=60, velocity=17, time=1),
        MetaMessage("set_tempo", tempo=550000),
        Message("sysex", data=[1, 127, 2]),
        UnknownMetaMessage(0x23, data=[0, 128, 255]),
        Message("note_on", note=61, velocity=100, time=13),
        Message("note_off", note=61),
        Message("note_off", note=47),
        Message("note_on", note=32),
        MetaMessage("end_of_track", time=29),
    ])
    stream = BytesIO()
    mido.MidiFile(type=0, tracks=[track], ticks_per_beat=97).save(file=stream)
    stream.seek(0)
    return mido.MidiFile(file=stream)


class MidiTests(unittest.TestCase):
    def test_rule_order_and_overlap_exception(self):
        midi = fixture()
        result = check_performance(midi)
        self.assertEqual(result, dict(messages=19, paired=2, selected=2,
                                      overlapException=True, changed=[2, 1]))
        bridge.verify(fixture(), midi)

    def test_performance_velocity_domain(self):
        track = MidiTrack()
        for velocity in range(1, 128):
            # All positive velocities, inside and outside the affected octave.
            for pitch in (59, 60, 71, 72):
                track.extend([Message("note_on", note=pitch, velocity=velocity),
                              Message("note_off", note=pitch, velocity=velocity, time=3)])
        track.append(MetaMessage("end_of_track"))
        result = check_performance(mido.MidiFile(type=0, tracks=[track]))
        self.assertEqual(result["selected"], 254)
        self.assertEqual(result["changed"], [250, 0])

    def test_edge_cases(self):
        result = bridge.check(fixture())
        self.assertTrue(result["overlapEdit"])
        for field in ("overlaps", "zeroLength", "unmatchedOff", "unmatchedOn"):
            self.assertEqual(result["counts"][field], 1)
        self.assertEqual(result["counts"]["paired"], 2)

    def test_fifo_keeps_release_and_order(self):
        score, _, _ = bridge.import_score(fixture())
        notes = [v for v in score["tracks"][0]["events"].values() if v["kind"] == "note"]
        self.assertEqual([(v["duration"]["num"], v["offType"], v["release"]) for v in notes],
                         [(3, "note_on", 0), (4, "note_off", 17)])

    def test_port_and_channel_isolation(self):
        track = MidiTrack([
            Message("note_on", note=64), Message("note_on", note=64, channel=1),
            MetaMessage("midi_port", port=1), Message("note_on", note=64),
            Message("note_off", note=64, time=1), MetaMessage("midi_port", port=0),
            Message("note_off", note=64, time=2), Message("note_off", note=64, channel=1),
            MetaMessage("end_of_track"),
        ])
        result = bridge.check(mido.MidiFile(type=0, tracks=[track]))
        self.assertEqual(result["counts"]["paired"], 3)
        self.assertFalse(result["overlapEdit"])

    def test_reject_unsupported(self):
        for midi in [mido.MidiFile(type=2), mido.MidiFile(ticks_per_beat=-25)]:
            with self.assertRaises(ValueError):
                bridge.import_score(midi)
        with self.assertRaises(ValueError):
            bridge.ticks(bridge.beat(1, 3), 97)

    def test_check_detects_timing_and_message_loss(self):
        a, b = fixture(), fixture()
        b.tracks[0][5].time += 1
        with self.assertRaises(AssertionError):
            bridge.verify(a, b)
        with self.assertRaises(ValueError):
            bridge.verify(a, mido.MidiFile(type=0, tracks=[MidiTrack()], ticks_per_beat=97))

    def test_note_crossing_multiple_tempos(self):
        changes = MidiTrack([
            MetaMessage("set_tempo", tempo=1000000, time=480),
            MetaMessage("set_tempo", tempo=750000, time=480),
            MetaMessage("set_tempo", tempo=250000),
            MetaMessage("end_of_track"),
        ])
        voice = MidiTrack([
            Message("note_on", note=60, time=240),
            Message("note_off", note=60, time=960),
            MetaMessage("end_of_track"),
        ])
        midi = mido.MidiFile(type=1, tracks=[changes, voice], ticks_per_beat=480)
        result = bridge.check(midi)
        self.assertEqual(result["endFrame"], 71662)
        payload, _, _ = bridge.import_score(midi)
        evaluated = bridge.evaluate("midi.nix", payload)
        note, = [item for item in evaluated["events"] if item["value"]["kind"] == "note"]
        self.assertEqual(note["frames"], {"on": 11025, "off": 71662})
        note["frames"]["off"] += 1
        with self.assertRaises(AssertionError):
            bridge.verify_clock(midi, evaluated)

    def test_simultaneous_tempo_follows_source_order(self):
        first = MidiTrack([MetaMessage("set_tempo", tempo=800000), MetaMessage("end_of_track")])
        # Lexical ordering m10 < m2 would select the wrong last tempo.
        second = MidiTrack([MetaMessage("set_tempo", tempo=500000 + 10000 * n)
                            for n in range(11)] + [MetaMessage("end_of_track", time=480)])
        midi = mido.MidiFile(type=1, tracks=[first, second], ticks_per_beat=480)
        self.assertEqual(bridge.check(midi)["endFrame"], 26460)
