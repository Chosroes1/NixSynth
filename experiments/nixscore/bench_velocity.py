"""Measure Nix rule evaluation and compare two orders with the existing renderers."""
import argparse
import json
from pathlib import Path
from statistics import median
import tempfile
from time import perf_counter

import mido
import numpy as np
import soundfile as sf

from blocks import BlockRenderer
from evaluate import ROOT, evaluate
from lab import address, beat
from midi_export import PPQ, write_midi
from mixgraph import MixGraph
from pluck import RATE, SEED, bounds, compare, render, render_pair
from production import INPUT_GAIN, project_pair
from stems import project_tracks


def query(example, view, **options):
    return evaluate("examples/rules/study.nix",
                    dict(example=example, view=view, rate=RATE, **options), roots=[ROOT])


def encode(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode()


def save(path, data):
    with path.open("xb") as target:
        target.write(encode(data) + b"\n")


def takes(example, directory, *, query=query):
    results = []
    for label, swap in (("A", False), ("B", True)):
        session = query(example, "session", swap=swap)
        path = directory / f"{label}.json"
        save(path, session)
        loaded = json.loads(path.read_bytes())
        live = query(example, "render", swap=swap)
        replay = query(example, "render", session=loaded)
        if session != loaded or live != replay or replay["after"]["issues"]:
            raise AssertionError(f"{example}/{label} failed source/session comparison")
        if query(example, "render", session=loaded) != replay:
            raise AssertionError("Repeated evaluation changed the result")
        results.append(replay)
    return results


def measure(example, session, rounds, *, query=query):
    # Rotate the first view across rounds. Each evaluation has a fresh process.
    views = ("compact", "focused", "paths")
    rows = {}
    expected = {}
    for i in range(rounds):
        for view in views[i % 3:] + views[:i % 3]:
            for source in ("source", "session") if i % 2 == 0 else ("session", "source"):
                options = {} if source == "source" else dict(session=session)
                start = perf_counter()
                data = query(example, view, **options)
                elapsed = round(1000 * (perf_counter() - start), 3)
                if data["issues"] or data != expected.setdefault(view, data):
                    raise AssertionError(f"Inconsistent {source}/{view}")
                row = rows.setdefault(source, {}).setdefault(view, dict(ms=[], bytes=len(encode(data))))
                row["ms"].append(elapsed)
    for group in rows.values():
        for row in group.values():
            row["medianMs"] = median(row["ms"])
    if (expected["focused"]["event"] not in expected["paths"]["events"]
            or any(not expected["compact"].items() <= v.items() for v in expected.values())):
        raise AssertionError("Projection changed the result")
    return rows


def verify_midi(directory, a, b, *, title="Velocity study"):
    """The exported scores must differ at precisely one note-on velocity."""
    tracks = sorted({e["effective"]["track"] for e in a["after"]["events"]})
    def messages(label, take):
        path = directory / f"{label}.mid"
        write_midi(dict(take, tracks=tracks, title=title), path)
        midi = mido.MidiFile(path)
        if midi.ticks_per_beat != PPQ:
            raise AssertionError("Unexpected PPQ")
        for index, track in enumerate(midi.tracks):
            tick = 0
            for message in track:
                tick += message.time
                yield index, tick, message

    diffs = [(x, y) for x, y in zip(messages("A", a), messages("B", b), strict=True) if x != y]
    if len(diffs) != 1:
        raise AssertionError("Expected one different MIDI message")
    (track, tick, left), (other, when, right) = diffs[0]
    if (track != other or tick != when or left.type != "note_on"
            or left.copy(velocity=right.velocity) != right):
        raise AssertionError("Unexpected MIDI change")
    for take, msg in [(a, left), (b, right)]:
        note = next(e["effective"] for e in take["after"]["events"] if e["ref"] == take["target"])
        if (tracks[track-1] != note["track"] or msg.channel != track - 1 or msg.note != note["pitch"]
                or tick != beat(note["at"]) * PPQ or msg.velocity != round(note["velocity"] * 127)):
            raise AssertionError("MIDI change does not match the selected note")
    return dict(ppq=PPQ, tick=tick, track=tracks[track-1], pitch=left.note,
                velocity=[left.velocity, right.velocity])


def verify_audio(directory, a, b, *, path_field="velocityPath", field="velocity"):
    before, after = a["after"], b["after"]
    if (a["target"] != b["target"] or a["mix"] != b["mix"] or a["bpm"] != b["bpm"]
            or before["length"] != after["length"]):
        raise AssertionError("Mismatched inputs")
    changed = []
    for left, right in zip(before["events"], after["events"], strict=True):
        if left != right:
            if (left["ref"] != a["target"] or left["effective"][field] == right["effective"][field]
                    or left | {path_field: right[path_field],
                               "effective": left["effective"] | {field: right["effective"][field]}} != right):
                raise AssertionError("An unrelated event or field changed")
            changed.append((left, right))
    if len(changed) != 1:
        raise AssertionError("Expected a single intersection")
    left, right = changed[0]
    bpm = a["bpm"]
    frames = [bounds(e["effective"], bpm) for e in (left, right)]
    start = frames[0][0]
    off = min(f[1] for f in frames)
    end = max(f[2] for f in frames)
    study = dict(before=before, after=after, bpm=bpm)
    if a["mix"]:
        graph = MixGraph(a["mix"], project_tracks(before)[1], bpm)
        pair = project_pair(study, graph)
        for result, actual in zip((before, after), pair[:2], strict=True):
            score, names = project_tracks(result)
            stream = BlockRenderer(score, bpm, names, gain=INPUT_GAIN, mix=graph)
            np.testing.assert_array_equal(actual, np.concatenate(list(stream.blocks(997))))
    else:
        pair = render_pair(study)
        for result, actual in zip((before, after), pair[:2], strict=True):
            np.testing.assert_array_equal(actual, render(result, bpm))
    stats = compare(study, directory, pair=pair if a["mix"] else None)
    for name in ("A", "B", "B-minus-A"):
        info = sf.info(directory / f"{name}.wav")
        if (info.samplerate, info.channels, info.subtype, info.frames) != (RATE, 2, "PCM_24", len(pair[0])):
            raise AssertionError("Unexpected WAV metadata")
    x, y, diff = [sf.read(directory / f"{name}.wav")[0] for name in ("A", "B", "B-minus-A")]
    # Check the three independently quantized files within one 24-bit unit.
    np.testing.assert_allclose(y - x, diff, atol=2**-23, rtol=0)
    if diff[:start].any() or not diff[start:off].any() or not diff[off:end].any():
        raise AssertionError("Unexpected difference around the changed note")
    if bool(diff[end:].any()) != bool(a["mix"]):
        raise AssertionError("Unexpected feedback tail")
    # A duration change has two distinct releases. Never report a hybrid note.
    return dict(target=address(a["target"]), voices=len(after["events"]),
                noteFrames=frames if field == "duration" else list(frames[0]),
                paths=[left[path_field], right[path_field]],
                feedbackAfterRelease=bool(diff[end:].any()), **stats)


def run(directory, rounds):
    report = dict(directory=str(directory), rate=RATE, seed=SEED)
    for example in ("pair", "manual", "estuary"):
        folder = directory / example
        folder.mkdir()
        a, b = takes(example, folder)
        if example == "estuary":
            session = json.loads((folder / "A.json").read_bytes())
            report["timing"] = measure(example, session, rounds)
        report[example] = verify_audio(folder, a, b)
        report[example]["midi"] = verify_midi(folder, a, b)
    save(directory / "report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, choices=range(1, 31), default=5)
    args = parser.parse_args()
    out = ROOT.parents[1] / "out"
    out.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="velocity-", dir=out))
    print(json.dumps(run(folder, args.rounds), indent=2, allow_nan=False))
