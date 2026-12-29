"""Replay the Sketch timing edits, cross-check clocks, then export fresh takes."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile

import mido
import numpy as np

from bench_velocity import save
from blocks import BlockRenderer
from evaluate import ROOT, evaluate
from lab import unique_fields
from midi_check import check
from midi_export import UnrepresentableMarker, write_midi
from mixgraph import MixGraph
from pluck import RATE, bounds, frame, write_checked
from production import INPUT_GAIN, Mixdown
from stems import StemCache, project_tracks
from tempo_map import TempoMap


def query(**args):
    return evaluate("examples/timeline/query.nix", args, roots=[ROOT])


def check_audio(study, cache, mixdown):
    clock = TempoMap(study["timeline"]["speeds"])
    for e, expected in zip(study["after"]["events"], study["frames"], strict=True):
        start, off, _ = bounds(e["effective"], clock)
        if (start, off) != (expected["on"], expected["off"]):
            raise AssertionError(f"Clock mismatch at {e['ref']}")
    ordered, names = project_tracks(study["after"])
    graph = MixGraph(study["mix"], study["tracks"], clock)
    stems = cache.prepare(ordered, clock, names)
    mixdown.graph = graph
    audio = mixdown.update(ordered, clock, names, stems)
    cold = BlockRenderer(ordered, clock, names, gain=INPUT_GAIN, mix=graph)
    np.testing.assert_array_equal(audio, np.concatenate(list(cold.blocks(997))))
    # Seek into the sustained bell on either side of the speed change.
    for at in (clock.positions[-1] - Fraction(1, 4), clock.positions[-1] + Fraction(1, 4)):
        if at < 0:
            continue
        pos = frame(at, clock)
        if pos >= len(audio):
            continue
        cursor = clock.position(Fraction(pos, RATE))
        if frame(cursor, clock) != pos or abs(clock.seconds(at)*RATE - pos) > Fraction(1, 2):
            raise AssertionError("Unexpected cursor position")
        clip = np.concatenate(list(cold.blocks(257, pos, min(len(audio), pos+RATE))))
        np.testing.assert_array_equal(clip, audio[pos:pos+RATE])
    return audio, dict(stem=cache.report["current"]["tracks"]["bells"],
                       mix=mixdown.report, automation=graph.lanes["gain"].frames.tolist())


def run(directory):
    sessions = query()
    cache, mix = StemCache(), Mixdown(None)
    takes, versions = {}, {}
    for label in ("original", "pinned", "fixed", "follow"):
        path = directory / f"{label}.json"
        save(path, sessions[label])
        study = query(session=json.loads(path.read_bytes()))
        if study != query(session=sessions[label]):
            raise AssertionError("Replay differs from in-memory edit")
        midi = directory / f"{label}.mid"
        messages = write_midi(study, midi)
        audio, stats = check_audio(study, cache, mix)
        if check(mido.MidiFile(midi))["endFrame"] != len(audio):
            raise AssertionError("MIDI and audio disagree on the score end")
        takes[label] = audio
        versions[label] = dict(**stats, midi=messages,
                               wav=write_checked(directory / f"{label}.wav", audio))
    np.testing.assert_array_equal(takes["original"], takes["pinned"])
    np.testing.assert_array_equal(takes["pinned"], takes["fixed"])
    if not versions["fixed"]["mix"]["reused"] or versions["follow"]["mix"]["reused"]:
        raise AssertionError("Unexpected mix invalidation")
    preview = np.concatenate([takes["fixed"], np.zeros((RATE//2, 2)), takes["follow"]])
    result = dict(directory=str(directory), versions=versions,
                  preview=write_checked(directory / "preview.wav", preview))
    save(directory / "report.json", result)
    return result


def export_session(directory, session):
    study = query(session=session)
    audio, stats = check_audio(study, StemCache(), Mixdown(None))
    save(directory / "session.json", session)
    wav = write_checked(directory / "preview.wav", audio)
    # Some rational positions and meters cannot be represented in 480 PPQ MIDI.
    try:
        midi = write_midi(study, directory / "preview.mid")
    except UnrepresentableMarker as exc:
        midi = {"skipped": str(exc)}
    result = dict(directory=str(directory), timeline=study["timeline"],
                  **stats, wav=wav, midi=midi)
    save(directory / "report.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--draft", help="Preview a JSON patch to Sketch markers, - for stdin")
    source.add_argument("--session", help="Review a saved Sketch timeline, - for stdin")
    parser.add_argument("--render", action="store_true", help="Export the reviewed edit in a new directory")
    args = parser.parse_args()
    out = ROOT.parents[1] / "out"
    path = args.draft or args.session
    if path:
        raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        payload = json.loads(raw, object_pairs_hook=unique_fields)
        review = query(preview=True, **{"draft" if args.draft else "session": payload})
        if args.render and not review["issues"]:
            out.mkdir(exist_ok=True)
            directory = Path(tempfile.mkdtemp(prefix="timeline-", dir=out))
            review["export"] = export_session(directory, review["session"])
        print(json.dumps(review, indent=2, allow_nan=False))
        return 1 if review["issues"] else 0
    if args.render:
        parser.error("--render requires --draft or --session")
    out.mkdir(exist_ok=True)
    print(json.dumps(run(Path(tempfile.mkdtemp(prefix="timeline-", dir=out))), indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
