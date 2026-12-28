"""Read-only cross-field experiment on PPQ MIDI. Emit aggregate counts only."""
from io import BytesIO
import json

import mido

from evaluate import ROOT, evaluate
from midi_check import export_score, import_score, verify, verify_clock


def check(midi):
    data, counts, probe = import_score(midi)
    exception = None
    if probe is not None:
        track, order, velocity = probe
        exception = dict(ref=dict(path=[f"track-{track}"], pattern="track", event=f"m{order}"),
                         velocity=64 if velocity != 64 else 63)
    # Expected changes are indexed by the original absolute message order,
    # independent of Nix attribute ordering and the note's pitch or onset.
    selected = {(i, n["onOrder"]): n["velocity"]
                for i, track in enumerate(data["tracks"]) for n in track["events"].values()
                if n["kind"] == "note" and 60 <= n["pitch"] < 72}
    sizes = [len(selected)] * 3 + ([1] if exception else [])
    changes = []
    for swap in (False, True):
        result = evaluate("examples/performance/midi.nix", dict(data, swap=swap, probe=exception))
        if result["members"] != sizes:
            raise AssertionError("Selection changed after transposing the notes")
        stream = BytesIO()
        export_score(result).save(file=stream)
        stream.seek(0)
        restored = mido.MidiFile(file=stream)
        verify_clock(midi, result)
        expected = mido.MidiFile(type=midi.type, ticks_per_beat=midi.ticks_per_beat,
                                 tracks=[mido.MidiTrack(track) for track in midi.tracks])
        updates = {} if swap else {k: max(1, round(v * .8)) for k, v in selected.items()}
        if probe:
            updates[probe[:2]] = exception["velocity"]
        changed = 0
        for (i, j), velocity in updates.items():
            old = midi.tracks[i][j]
            expected.tracks[i][j] = old.copy(velocity=velocity)
            changed += old.velocity != velocity
        verify(expected, restored)
        changes.append(changed)
    return dict(messages=sum(map(len, midi.tracks)), paired=counts["paired"],
                selected=len(selected), overlapException=bool(probe), changed=changes)


if __name__ == "__main__":
    files = sorted((ROOT.parents[1] / "assets/midi").rglob("*.mid"))
    if not files:
        raise SystemExit("No local MIDI fixtures")
    print(json.dumps([dict(file=path.name, **check(mido.MidiFile(path))) for path in files],
                     ensure_ascii=False, indent=2))
