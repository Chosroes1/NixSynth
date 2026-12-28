"""Read-only MIDI → NixScore → in-memory MIDI round trip and edit probe."""

import argparse
from collections import Counter, defaultdict, deque
from fractions import Fraction
from io import BytesIO
import json
from pathlib import Path

import mido
from mido.midifiles.meta import UnknownMetaMessage

from evaluate import ROOT, evaluate


def beat(ticks, ppq):
    return {"num": ticks, "den": ppq}


def ticks(value, ppq):
    result = Fraction(value["num"], value["den"]) * ppq
    if result.denominator != 1:
        raise ValueError("Beat is off the source PPQ grid")
    return int(result)


def raw_event(message, order, at):
    data = message.dict()
    del data["time"]
    # Keep arbitrary MIDI text bytes, including embedded NUL, out of Nix strings.
    for field in ("text", "name"):
        if field in data:
            data[field] = list(data[field].encode("latin1"))
    return dict(kind="midi", at=at, order=order, meta=message.is_meta, message=data)


def decode_raw(event):
    data = event["message"].copy()
    for field in ("text", "name"):
        if field in data:
            data[field] = bytes(data[field]).decode("latin1")
    if data["type"] == "unknown_meta":
        return UnknownMetaMessage(**data)
    cls = mido.MetaMessage if event["meta"] else mido.Message
    return cls.from_dict(data)


def import_score(midi):
    ppq = midi.ticks_per_beat
    if midi.type not in (0, 1) or ppq <= 0:
        raise ValueError("Only synchronous PPQ MIDI (format 0 or 1) is supported")
    tracks = []
    counts = Counter()
    probe = None
    for index, track in enumerate(midi.tracks):
        active = defaultdict(deque)
        track_id = f"track-{index}"
        events = {}
        now = port = 0
        for order, message in enumerate(track):
            now += message.time
            event_id = f"m{order}"
            counts[message.type] += 1
            if message.type == "midi_port":
                port = message.port
            if message.type in ("note_on", "note_off"):
                queue = active[port, message.channel, message.note]
                if message.type == "note_on" and message.velocity:
                    if queue:
                        counts["overlaps"] += 1
                    queue.append((now, order, message, len(queue) > 0))
                    continue
                if queue:
                    start, first, on, overlap = queue.popleft()
                    if start < now:
                        events[f"m{first}"] = dict(
                            kind="note", at=beat(start, ppq), duration=beat(now - start, ppq),
                            pitch=on.note, velocity=on.velocity, channel=on.channel,
                            onOrder=first, offOrder=order, release=message.velocity,
                            offType=message.type,
                        )
                        counts["paired"] += 1
                        if overlap and probe is None:
                            probe = (index, first, on.velocity)
                        continue
                    # Zero-length note pairs remain two precisely ordered messages.
                    events[f"m{first}"] = raw_event(on, first, beat(start, ppq))
                    counts["zeroLength"] += 1
                else:
                    counts["unmatchedOff"] += 1
            events[event_id] = raw_event(message, order, beat(now, ppq))
        for queue in active.values():
            for start, first, on, _ in queue:
                events[f"m{first}"] = raw_event(on, first, beat(start, ppq))
                counts["unmatchedOn"] += 1
        tracks.append(dict(id=track_id, events=events, length=beat(now, ppq)))
    return dict(type=midi.type, ppq=ppq, rate=44100, tracks=tracks, edits=[]), counts, probe


def export_score(score):
    ppq = score["ppq"]
    midi = mido.MidiFile(type=score["type"], ticks_per_beat=ppq)
    tracks = {key: [] for key in score["tracks"]}
    for item in score["events"]:
        track_id, = item["ref"]["path"]
        pending = tracks[track_id]
        note = item["value"]
        start = ticks(note["at"], ppq)
        if note["kind"] == "midi":
            pending.append((start, note["order"], decode_raw(note)))
        else:
            end = start + ticks(note["duration"], ppq)
            common = dict(channel=note["channel"], note=note["pitch"])
            on = mido.Message("note_on", velocity=note["velocity"], **common)
            off = mido.Message(note["offType"], velocity=note["release"], **common)
            pending.extend([(start, note["onOrder"], on), (end, note["offOrder"], off)])
    for pending in tracks.values():
        track = mido.MidiTrack()
        midi.tracks.append(track)
        last = 0
        for at, _, msg in sorted(pending, key=lambda row: row[:2]):
            track.append(msg.copy(time=at - last))
            last = at
    return midi


def verify_clock(midi, score):
    """Independent integer tick accumulation against every Nix frame."""
    indexes = {key: i for i, key in enumerate(score["tracks"])}
    frames = {}
    for item in score["events"]:
        track = indexes[item["ref"]["path"][0]]
        note = item["value"]
        if note["kind"] == "note":
            frames[track, note["onOrder"]] = item["frames"]["on"]
            frames[track, note["offOrder"]] = item["frames"]["off"]
        else:
            frames[track, note["order"]] = item["frames"]["on"]

    events = []
    for index, track in enumerate(midi.tracks):
        tick = 0
        for order, message in enumerate(track):
            tick += message.time
            events.append((tick, index, order, message))
    last = elapsed = frame = 0
    tempo = 500000
    for tick, index, order, message in sorted(events):
        elapsed += (tick - last) * tempo
        last = tick
        frame = round(Fraction(elapsed * score["rate"], midi.ticks_per_beat * 1000000))
        if frames.pop((index, order), None) != frame:
            raise AssertionError(f"Physical time changed at track {index}, message {order}")
        if message.type == "set_tempo":
            tempo = message.tempo
    if frames or score["frames"] != frame:
        raise AssertionError("Clock length or event count differs")


def roundtrip(source):
    evaluated = evaluate("midi.nix", source)
    span = max(ticks(t["length"], source["ppq"]) for t in source["tracks"])
    if ticks(evaluated["length"], source["ppq"]) != span:
        raise AssertionError("Parallel track length changed")
    stream = BytesIO()
    export_score(evaluated).save(file=stream)
    stream.seek(0)
    result = mido.MidiFile(file=stream)
    verify_clock(result, evaluated)
    return result, evaluated["frames"]


def verify(original, result, change=None):
    def header(m):
        return m.type, m.ticks_per_beat, len(m.tracks)

    if header(original) != header(result):
        raise AssertionError("MIDI header changed")
    changed = 0
    for i, (before, after) in enumerate(zip(original.tracks, result.tracks, strict=True)):
        for j, (a, b) in enumerate(zip(before, after, strict=True)):
            if change and (i, j) == change[:2]:
                if b.velocity == a.velocity:
                    raise AssertionError("Probe had no effect")
                a = a.copy(velocity=change[2])
                changed += 1
            if a.dict() != b.dict():
                raise AssertionError(f"Changed event in track {i}, message {j}: {a.type} → {b.type}")
    if changed != int(change is not None):
        raise AssertionError("Missing edit target")


def check(midi):
    data, counts, probe = import_score(midi)
    clean, end_frame = roundtrip(data)
    verify(midi, clean)
    if probe is not None:
        index, order, velocity = probe
        new_velocity = 1 if velocity == 127 else velocity + 1
        ref = dict(path=[f"track-{index}"], pattern="track", event=f"m{order}")
        data["edits"] = [{"ref": ref, "set": {"velocity": new_velocity}}]
        edited, _ = roundtrip(data)
        verify(midi, edited, (index, order, new_velocity))
    return dict(format=midi.type, ppq=midi.ticks_per_beat, tracks=len(midi.tracks),
                messages=sum(map(len, midi.tracks)), counts=counts, overlapEdit=probe is not None,
                rate=data["rate"], endFrame=end_frame)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args()
    files = args.files or sorted((ROOT.parents[1] / "assets/midi").rglob("*.mid"))
    if not files:
        parser.error("No MIDI files found")
    results = [dict(file=path.name, **check(mido.MidiFile(path))) for path in files]
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
