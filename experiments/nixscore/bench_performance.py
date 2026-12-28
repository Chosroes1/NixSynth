"""Compare pitch-dependent dynamics in Nix, saved sessions, MIDI and audio."""
import argparse
import json
from pathlib import Path
import tempfile

import numpy as np

from bench_velocity import measure, save, takes, verify_audio, verify_midi
from evaluate import ROOT, evaluate
from lab import address
from listen import write_page
from midi_export import write_midi
from pluck import RATE, SEED, render, render_pair, write_checked
from stems import StemCache, project_tracks


def query(example, view, **options):
    return evaluate("examples/performance/study.nix",
                    dict(example=example, view=view, rate=RATE, **options), roots=[ROOT])


def target(take):
    event, = [e for e in take["after"]["events"] if e["ref"] == take["target"]]
    return event


def check_order(a, b):
    """Scalar reference independent of Nix's two-field fold."""
    left, right = target(a), target(b)
    note = left["inherited"]
    if note != right["inherited"]:
        raise AssertionError("The two takes have different inputs")
    for event, first in ((left, "lift"), (right, "byPitch")):
        path = event["performancePath"]
        if path[0]["name"] != first:
            raise AssertionError("Unexpected order")
        current = dict(pitch=note["pitch"], velocity=note["velocity"])
        for step in path:
            if step["input"] != current or step["bypass"]:
                raise AssertionError("Unexpected step input")
            expected = current.copy()
            if step["name"] == "lift":
                expected["pitch"] += 12
            elif step["name"] == "byPitch":
                if current["pitch"] >= (84 if a["mix"] else 72):
                    expected["velocity"] *= .8
            elif step["name"] == "manual":
                expected["velocity"] = .5
            else:
                raise AssertionError("Unexpected step")
            if expected != step["output"]:
                raise AssertionError("Unexpected step output")
            current = expected
        if event["effective"] != note | current:
            raise AssertionError("Trace does not explain the note")


def verify_masked(directory, a, b):
    """A final manual value hides the audible difference, never the history."""
    left, right = target(a), target(b)
    if (a["target"] != b["target"] or left["performancePath"] == right["performancePath"]
            or left["effective"]["velocity"] != .5 or a["bpm"] != b["bpm"]):
        raise AssertionError("Missing masked change")
    for x, y in zip(a["after"]["events"], b["after"]["events"], strict=True):
        if x != y and (x != left or dict(x, performancePath=y["performancePath"]) != y):
            raise AssertionError("Unexpected change outside the target path")
    study = dict(before=a["after"], after=b["after"], bpm=a["bpm"])
    x, y, reused = render_pair(study)
    if reused != len(study["after"]["events"]):
        raise AssertionError("A path-only edit invalidated a voice")
    np.testing.assert_array_equal(x, y)
    gain = .85 / np.max(abs(x))
    cache = StemCache()
    stats = {}
    for label, take, samples in (("A", a, x), ("B", b, y)):
        np.testing.assert_array_equal(samples, render(take["after"], take["bpm"]))
        ordered, names = project_tracks(take["after"])
        cache.prepare(ordered, take["bpm"], names)
        write_midi(dict(take, tracks=sorted(set(names)), title="Masked order"), directory / f"{label}.mid")
        path = directory / f"{label}.wav"
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
        stats[label] = write_checked(path, samples * gain)
    for suffix in ("mid", "wav"):
        if (directory / f"A.{suffix}").read_bytes() != (directory / f"B.{suffix}").read_bytes():
            raise AssertionError(f"Different masked {suffix} files")
    if any(t["synthesized"] for t in cache.report["current"]["tracks"].values()):
        raise AssertionError("Unnecessary stem render")
    return dict(target=address(a["target"]), paths=[left["performancePath"], right["performancePath"]],
                reusedVoices=reused, gain=float(gain), identicalMidi=True, identicalWav=True, **stats)


def audition(folder, a, b, stats):
    tracks = sorted({e["effective"]["track"] for e in a["after"]["events"]})
    study = dict(before=a["after"], after=b["after"], tracks=tracks,
                 title="Estuary · Upper register" if a["mix"] else "Five to Seven · E5")
    return write_page(folder, study, stats, targets=[address(a["target"])], action="pitch-order")


def run(directory, rounds):
    report = dict(directory=str(directory), rate=RATE, seed=SEED)
    for example in ("pair", "masked", "estuary"):
        folder = directory / example
        folder.mkdir()
        a, b = takes(example, folder, query=query)
        check_order(a, b)
        if example == "masked":
            report[example] = verify_masked(folder, a, b)
            continue
        report[example] = verify_audio(folder, a, b, path_field="performancePath")
        audition(folder, a, b, report[example])
        report[example]["midi"] = verify_midi(folder, a, b, title="Pitch and dynamics")
        if example == "estuary":
            session = json.loads((folder / "A.json").read_bytes())
            report["timing"] = measure(example, session, rounds, query=query)
    save(directory / "report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, choices=range(1, 31), default=5)
    args = parser.parse_args()
    out = ROOT.parents[1] / "out"
    out.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="performance-", dir=out))
    print(json.dumps(run(folder, args.rounds), indent=2, allow_nan=False))
