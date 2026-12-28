"""Deliberately lossy performance export for fixed-tempo studies."""

from fractions import Fraction
import hashlib
from io import BytesIO

import mido

from midi_check import ticks, verify

PPQ = 480
CHANNELS = {"lights": 0, "wood": 1}


def performance(study):
    result = study["after"]
    if result["issues"]:
        raise ValueError(result["issues"])
    tempo = round(Fraction(60000000, study["bpm"]))
    span = ticks(result["length"], PPQ)
    channels = CHANNELS
    if "tracks" in study:
        if len(study["tracks"]) > 16:
            raise ValueError("More than 16 tracks require explicit MIDI routing")
        channels = {name: i for i, name in enumerate(study["tracks"])}
    events = {name: [] for name in channels}
    omitted = set()
    silent = 0
    for item in result["events"]:
        note, ref = item["effective"], item["ref"]
        if item["muted"] or note["velocity"] == 0:
            silent += 1
            continue
        name = note.get("track", ref["pattern"])
        if name not in channels:
            raise ValueError(f"No MIDI channel for {name}")
        pitch = note["pitch"]
        if not 0 <= pitch <= 127 or int(pitch) != pitch or not 0 < note["velocity"] <= 1:
            raise ValueError(f"Unrepresentable pitch or velocity at {ref}")
        start = ticks(note["at"], PPQ)
        end = start + ticks(note["duration"], PPQ)
        velocity = max(1, round(note["velocity"] * 127))
        events[name].extend([(start, velocity, int(pitch)), (end, 0, int(pitch))])
        omitted.update("params." + key for key in note["params"])
        if "engine" in note:
            omitted.add("engine")

    midi = mido.MidiFile(type=1, ticks_per_beat=PPQ)
    midi.tracks.append(mido.MidiTrack([
        mido.MetaMessage("track_name", name=study["title"]),
        mido.MetaMessage("set_tempo", tempo=tempo),
        mido.MetaMessage("time_signature", numerator=4, denominator=4),
        mido.MetaMessage("end_of_track", time=span),
    ]))
    for name, notes in events.items():
        track = mido.MidiTrack([mido.MetaMessage("track_name", name=name)])
        active = set()
        last = 0
        # Release before retrigger at the same tick. Refuse ambiguous unisons.
        for at, velocity, pitch in sorted(notes):
            if velocity:
                if pitch in active:
                    raise ValueError(f"Overlapping MIDI pitch {pitch} in {name} at tick {at}")
                active.add(pitch)
            else:
                active.remove(pitch)
            kind = "note_on" if velocity else "note_off"
            track.append(mido.Message(kind, channel=channels[name], note=pitch,
                                      velocity=velocity, time=at - last))
            last = at
        track.append(mido.MetaMessage("end_of_track", time=max(0, span - last)))
        midi.tracks.append(track)
    report = dict(ppq=PPQ, tempoMicros=tempo, channels=channels,
                  notes=sum(map(len, events.values())) // 2, skippedSilent=silent,
                  omitted=sorted(omitted) + ["identity", "transforms", "edit layer", "release tail"])
    return midi, report


def write_midi(study, path):
    midi, report = performance(study)
    stream = BytesIO()
    midi.save(file=stream)
    encoded = stream.getvalue()
    verify(midi, mido.MidiFile(file=BytesIO(encoded)))
    if path.is_symlink() or path.exists():
        if (path.is_symlink() or not path.is_file() or path.stat().st_size != len(encoded)
                or path.read_bytes() != encoded):
            raise FileExistsError(f"Choose a new file. Different MIDI at {path}")
    else:
        with path.open("xb") as dest:
            dest.write(encoded)
    verify(midi, mido.MidiFile(path))
    return dict(report, sha256=hashlib.sha256(encoded).hexdigest())
