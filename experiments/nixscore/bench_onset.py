"""Check a bar of swing against the original score, MIDI and uncached audio."""
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import tempfile

import mido
import numpy as np
import soundfile as sf

from bench_articulation import match_attack
from bench_performance import target
from bench_velocity import save
from blocks import BlockRenderer
from evaluate import ROOT, evaluate
from lab import address
from listen import write_page
from midi_export import PPQ, write_midi
from mixgraph import MixGraph
from pluck import RATE, beats, bounds, compare, frame, render, write_checked
from production import INPUT_GAIN, Mixdown
from stems import StemCache, project_tracks


def query(view, **options):
    return evaluate("examples/onset/study.nix", dict(view=view, rate=RATE, **options), roots=[ROOT])


def reopen(directory, label):
    path = directory / f"{label}.json"
    save(path, query("session", version=label))
    session = json.loads(path.read_bytes())
    live = query("render", version=label)
    replay = query("render", session=session)
    if live != replay or replay["after"]["issues"] or query("render", session=session) != replay:
        raise AssertionError(f"Cannot replay {label} consistently")
    return replay


def check_score(original, result, label):
    # Select by reference here, independently of the Nix beat predicate.
    expected = {f"glass/home/1/glass-dm-full/step-{i}": 48 + Fraction(i, 2) for i in (1, 3, 5, 7)}
    if beats(result["length"]) != 64 or original["length"] != result["length"] or len(result["events"]) != 455:
        raise AssertionError("Unexpected arrangement")
    targets = []
    for old, new in zip(original["events"], result["events"], strict=True):
        ref = address(old["ref"])
        if ref not in expected:
            if old != new:
                raise AssertionError(f"Unrelated change at {ref}")
            continue
        x, y = old["effective"], new["effective"]
        at = expected.pop(ref)
        gate = Fraction(3, 8) if label == "A" else Fraction(5, 24)
        if (beats(x["at"]) != at or beats(x["duration"]) != Fraction(3, 8)
                or beats(y["at"]) != at + Fraction(1, 6) or beats(y["duration"]) != gate
                or x | dict(at=y["at"], duration=y["duration"]) != y
                or old | dict(effective=y, onsetPath=new["onsetPath"]) != new):
            raise AssertionError(f"Incorrect move at {ref}")
        targets.append(ref)
    if expected:
        raise AssertionError(f"Missing notes {expected}")
    return targets


def midi_messages(directory, take, tracks, label):
    path = directory / f"{label}.mid"
    write_midi(dict(take, tracks=tracks), path)
    midi = mido.MidiFile(path)
    if midi.ticks_per_beat != PPQ:
        raise AssertionError("Unexpected PPQ")
    messages = Counter()
    for i, track in enumerate(midi.tracks):
        tick = 0
        for msg in track:
            tick += msg.time
            messages[i, tick, tuple(msg.bytes())] += 1
    return messages


def verify_moves(messages, original, targets, tracks):
    # Reorderings can change many delta ticks. Only absolute endpoints matter.
    channel = tracks.index("glass")
    expected = messages["original"].copy()
    for label, kind in (("B", "note_on"), ("A", "note_off")):
        for event in original["events"]:
            if address(event["ref"]) not in targets:
                continue
            n = event["effective"]
            tick = beats(n["at"]) * PPQ
            velocity = round(n["velocity"] * 127)
            if kind == "note_off":
                tick += beats(n["duration"]) * PPQ
                velocity = 0
            data = tuple(mido.Message(kind, channel=channel, note=n["pitch"], velocity=velocity).bytes())
            key = channel + 1, tick, data
            if expected[key] != 1:
                raise AssertionError("Missing or ambiguous source note")
            del expected[key]
            expected[channel + 1, tick + 80, data] += 1
        if expected != messages[label]:
            raise AssertionError(f"Unexpected MIDI changes in {label}")


def dry_preview(directory, results, bpm):
    # Keep absolute frame rounding, and let the last dry pluck ring out.
    clips = []
    for result in results.values():
        events = [e for e in result["events"] if e["ref"]["path"] in
                  (["glass", "home", "1"], ["glass", "home", "2"])]
        wave = render(dict(result, events=events), bpm)
        clips.append(wave[frame(Fraction(48), bpm):frame(Fraction(56), bpm) + 3 * RATE // 10])
    gap = np.zeros((RATE // 2, 2))
    wave = np.concatenate([clips[0], gap, clips[1], gap, clips[2]])
    gain = .6 / np.max(abs(wave))
    return dict(gain=float(gain), **write_checked(directory / "preview.wav", wave * gain))


def mix_versions(results, bpm, graph, targets):
    cache = StemCache()
    mix = Mixdown(graph)
    audio, reports = {}, {}
    previous = []
    for label, result in results.items():
        score, names = project_tracks(result)
        stems = cache.prepare(score, bpm, names)
        actual = mix.update(score, bpm, names, stems)
        stream = BlockRenderer(score, bpm, names, gain=INPUT_GAIN, mix=graph)
        np.testing.assert_array_equal(actual, np.concatenate(list(stream.blocks(997))))
        audio[label] = actual
        current = [bounds(e["effective"], bpm) for e in score["events"] if address(e["ref"]) in targets]
        if previous:
            rows = cache.report["current"]["tracks"]
            window = min(f[0] for f in previous + current), max(f[2] for f in previous + current)
            if (rows["glass"]["window"] != window
                    or any(row["synthesized"] for name, row in rows.items() if name != "glass")):
                raise AssertionError("Incorrect stem invalidation")
            reports[label] = dict(stem=rows["glass"], mix=mix.report,
                                  reused=sum(r["voices"] - r["synthesized"] for r in rows.values()))
        previous = current
    return audio, reports


def run(directory):
    takes = {label: reopen(directory, label) for label in ("original", "A", "B")}
    results = {label: take["after"] for label, take in takes.items()}
    original = results["original"]
    bpm = takes["original"]["bpm"]
    tracks = sorted(set(project_tracks(original)[1]))
    if any(t["bpm"] != bpm or t["mix"] != takes["original"]["mix"] for t in takes.values()):
        raise AssertionError("Tempo or routing changed")
    targets = check_score(original, results["A"], "A")
    if targets != check_score(original, results["B"], "B"):
        raise AssertionError("Different selections")
    messages = {k: midi_messages(directory, v, tracks, k) for k, v in takes.items()}
    verify_moves(messages, original, targets, tracks)
    graph = MixGraph(takes["original"]["mix"], tracks, bpm)
    audio, reports = mix_versions(results, bpm, graph, targets)
    study = dict(before=results["A"], after=results["B"], bpm=bpm, tracks=tracks, title=takes["A"]["title"])
    stats = compare(study, directory, pair=(audio["A"], audio["B"], reports["B"]["reused"]))
    stats["original"] = write_checked(directory / "original.wav", audio["original"] * stats["gain"])
    x, y, delta = [sf.read(directory / f"{name}.wav")[0] for name in ("A", "B", "B-minus-A")]
    np.testing.assert_allclose(y - x, delta, atol=2**-23, rtol=0)
    start, end = reports["B"]["stem"]["window"]
    if delta[:start].any() or not delta[start:end].any() or not delta[end:].any():
        raise AssertionError("Unexpected dry or feedback difference")
    # The last E5 crosses the bar in A. Remove its gate-dependent pluck
    # normalization in isolation, leaving the two project mixes untouched.
    frames = [bounds(target(take)["effective"], bpm) for take in takes.values()]
    if not (frames[1][0] == frames[2][0] and frames[0][1] == frames[2][1]
            and frames[2][1] < frame(Fraction(52), bpm) < frames[1][1]):
        raise AssertionError("Unexpected endpoints around beat 52")
    isolated = match_attack(directory, takes["A"], takes["B"], frames[1:])
    write_page(directory, study, stats, targets=targets, action="swing")
    report = dict(stats, directory=str(directory), transitions=reports, targets=targets,
                  noteFrames=frames, isolated=isolated,
                  ppq=PPQ, shiftTicks=80, preview=dry_preview(directory, results, bpm))
    save(directory / "report.json", report)
    return report


if __name__ == "__main__":
    out = ROOT.parents[1] / "out"
    out.mkdir(exist_ok=True)
    print(json.dumps(run(Path(tempfile.mkdtemp(prefix="onset-", dir=out))), indent=2, allow_nan=False))
