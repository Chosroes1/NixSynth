"""Halve selected PPQ gates in memory without reordering any input messages."""
from io import BytesIO
import json

import mido

from evaluate import ROOT, evaluate
from midi_check import export_score, import_score, ticks, verify, verify_clock


def check(midi):
    data, counts, _ = import_score(midi)
    expected = mido.MidiFile(type=midi.type, ticks_per_beat=midi.ticks_per_beat)
    selected = {}
    for track, source in zip(midi.tracks, data["tracks"], strict=True):
        changed = mido.MidiTrack(track)
        expected.tracks.append(changed)
        chosen = selected[source["id"]] = {}
        for key, n in source["events"].items():
            if n["kind"] != "note":
                continue
            off = n["offOrder"]
            duration = ticks(n["duration"], midi.ticks_per_beat)
            delta = duration // 2
            # Stay strictly after the previous message. This also preserves port
            # changes and FIFO order at overlaps. Halves must land on integer ticks.
            if duration % 2 or track[off].time <= delta or off + 1 == len(track):
                continue
            chosen[key] = True
            changed[off] = changed[off].copy(time=changed[off].time - delta)
            changed[off+1] = changed[off+1].copy(time=changed[off+1].time + delta)
    result = evaluate("examples/articulation/midi.nix", dict(data, selected=selected))
    stream = BytesIO()
    export_score(result).save(file=stream)
    stream.seek(0)
    restored = mido.MidiFile(file=stream)
    verify(expected, restored)
    verify_clock(restored, result)
    return dict(messages=sum(map(len, midi.tracks)), paired=counts["paired"],
                shortened=sum(map(len, selected.values())))


if __name__ == "__main__":
    files = sorted((ROOT.parents[1] / "assets/midi").rglob("*.mid"))
    if not files:
        raise SystemExit("No local MIDI fixtures")
    print(json.dumps([dict(file=path.name, **check(mido.MidiFile(path))) for path in files],
                     ensure_ascii=False, indent=2))
