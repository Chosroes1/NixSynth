"""Check gate order from saved Nix steps through MIDI, stems and final PCM."""
from fractions import Fraction
import json
from pathlib import Path
import tempfile

import mido
import numpy as np

from bench_performance import target
from bench_velocity import save, takes, verify_audio
from evaluate import ROOT, evaluate
from lab import address
from listen import write_page
from midi_export import PPQ, write_midi
from pluck import RATE, SEED, beats, synthesize, write_checked
from stems import StemCache, project_tracks


def query(example, view, **options):
    return evaluate("examples/articulation/study.nix",
                    dict(example=example, view=view, rate=RATE, **options), roots=[ROOT])


def check_order(a, b, limit):
    original = target(a)["inherited"]
    for take, order in ((a, ["scaleGate", "limitGate"]), (b, ["limitGate", "scaleGate"])):
        event = target(take)
        path = event["articulationPath"]
        if [s["name"] for s in path] != order or event["inherited"] != original:
            raise AssertionError("Unexpected input or order")
        gate = beats(original["duration"])
        for step in path:
            if step["bypass"] or step["writes"] != ["duration"] or beats(step["input"]["duration"]) != gate:
                raise AssertionError("Unexpected gate input")
            gate = gate / 2 if step["name"] == "scaleGate" else min(limit, gate)
            if beats(step["output"]["duration"]) != gate:
                raise AssertionError("Unexpected gate output")
        note = event["effective"]
        if note != original | {"duration": note["duration"]} or beats(note["duration"]) != gate:
            raise AssertionError("Unexpected change to target note")


def verify_releases(directory, a, b, tracks):
    # A note-off can move past other messages. Compare absolute times, including
    # the end of every track, after removing just the expected release.
    def read(label, take):
        path = directory / f"{label}.mid"
        write_midi(dict(take, tracks=tracks, title="Gate order"), path)
        midi = mido.MidiFile(path)
        note = target(take)["effective"]
        channel = tracks.index(note["track"])
        on = beats(note["at"]) * PPQ
        off = on + beats(note["duration"]) * PPQ
        remainder = []
        attacks = releases = 0
        for i, track in enumerate(midi.tracks):
            tick = 0
            for msg in track:
                tick += msg.time
                if (i == channel + 1 and msg.type in ("note_on", "note_off")
                        and msg.channel == channel and msg.note == note["pitch"]):
                    if tick == on and msg.type == "note_on" and msg.velocity == round(note["velocity"] * 127):
                        attacks += 1
                    if tick == off and msg.type == "note_off" and msg.velocity == 0:
                        releases += 1
                        continue
                remainder.append((i, msg.copy(time=tick)))
        if (midi.ticks_per_beat, attacks, releases) != (PPQ, 1, 1):
            raise AssertionError("Unexpected attack or release")
        return remainder, int(on), int(off)

    x, on, first = read("A", a)
    y, other, second = read("B", b)
    if x != y or on != other or first <= second:
        raise AssertionError("Expected only one earlier note-off")
    return dict(ppq=PPQ, on=on, off=[first, second])


def verify_window(a, b, frames):
    cache = StemCache()
    for take in (a, b):
        score, names = project_tracks(take["after"])
        cache.prepare(score, take["bpm"], names)
    rows = cache.report["current"]["tracks"]
    track = target(a)["effective"]["track"]
    row = rows[track]
    if (row["reasons"] != ["gate"] or row["window"] != (frames[0][0], max(f[2] for f in frames))
            or any(r["synthesized"] for k, r in rows.items() if k != track)):
        raise AssertionError("Unexpected stem invalidation")
    return row


def match_attack(directory, a, b, frames):
    """Isolate the pluck's gate-dependent RMS normalization from its envelope."""
    waves = []
    for take, (start, off, end) in zip((a, b), frames, strict=True):
        event = target(take)
        waves.append(synthesize(event["effective"], event["ref"], off - start, end - start))
    x, y = waves
    common = min(off - start for start, off, _ in frames)
    ratio = np.linalg.norm(x[:common]) / np.linalg.norm(y[:common])
    aligned = np.pad(y * ratio, ((0, len(x) - len(y)), (0, 0)))
    np.testing.assert_allclose(x[:common], aligned[:common], rtol=1e-12, atol=1e-14)
    delta = aligned - x
    changed = np.flatnonzero(np.max(abs(delta), axis=1) > 1e-12)
    if not len(changed) or changed[0] != common + 1:
        raise AssertionError("Unexpected start of the compensated release")
    gain = .65 / max(np.max(abs(w)) for w in (x, aligned, delta))
    folder = directory / "isolated"
    folder.mkdir()
    for name, wave in (("A", x), ("B", aligned), ("B-minus-A", delta)):
        write_checked(folder / f"{name}.wav", wave * gain)
    return dict(correctionDbB=float(20 * np.log10(ratio)), commonFrames=common,
                firstDifference=int(changed[0]), gain=float(gain))


def study(directory, example):
    a, b = takes(example, directory, query=query)
    check_order(a, b, Fraction(1, 2 if a["mix"] else 3))
    stats = verify_audio(directory, a, b, path_field="articulationPath", field="duration")
    tracks = sorted({e["effective"]["track"] for e in a["after"]["events"]})
    stats["midi"] = verify_releases(directory, a, b, tracks)
    stats["stem"] = verify_window(a, b, stats["noteFrames"])
    stats["isolated"] = match_attack(directory, a, b, stats["noteFrames"])
    page = dict(before=a["after"], after=b["after"], tracks=tracks,
                title="Estuary · D5" if a["mix"] else "Five to Seven · E4")
    write_page(directory, page, stats, targets=[address(a["target"])], action="gate-order")
    return stats


def run(directory):
    report = dict(directory=str(directory), rate=RATE, seed=SEED)
    for example in ("pair", "estuary"):
        folder = directory / example
        folder.mkdir()
        report[example] = study(folder, example)
    save(directory / "report.json", report)
    return report


if __name__ == "__main__":
    out = ROOT.parents[1] / "out"
    out.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="articulation-", dir=out))
    print(json.dumps(run(folder), indent=2, allow_nan=False))
