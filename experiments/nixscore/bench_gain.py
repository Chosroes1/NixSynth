"""Controlled gain comparisons on Footpath's first pluck. No project settings are changed."""
import argparse
import base64
import json
from pathlib import Path
import tempfile

import numpy as np
import soundfile as sf

from evaluate import ROOT
from pluck import RATE, SEED, apply_level, mono_voice, plan, release_seconds, write_checked
from production import INPUT_GAIN
from project import Project


SOURCE = ROOT / "examples/handwriting/sound.nix"
PREFIX = round(.4 * RATE)
METHODS = ("whole", "fixed", "reference")
# Vary one parameter per pair. All use the same pitch, attack noise and pan.
CASES = {
    "release": ({}, {"release": .8}),
    "gate": ({}, {"hold": 2}),
    "damped": ({"decay": .15}, {"decay": .15, "hold": 2}),
    "pick": ({}, {"pick": .06}),
    "velocity": ({}, {"velocity": .35}),
}


def tone(note, ref, *, hold=.5, release=.3, velocity=.7, **params):
    gate = round(hold * RATE)
    note = dict(note, velocity=velocity, params=dict(note["params"], release=release, **params))
    size = gate + round(release_seconds(note["params"]) * RATE)
    wave, rms = mono_voice(note, ref, gate, size)
    return note, gate, wave, rms


def generate():
    """Use one C4 for fixed gain, then recalibrate per patch for reference gain."""
    project = Project(SOURCE)
    voices, _ = plan(project.original, project.clock)
    first = min(voices, key=lambda v: v.start)
    note, ref = first.note, first.ref
    fixed = tone(note, ref)[-1]
    for case, sides in CASES.items():
        for side, changes in zip("AB", sides, strict=True):
            current, gate, wave, rms = tone(note, ref, **changes)
            # Same C4, patch and attack seed every time. Deliberately ignore
            # the played gate, release length and velocity when calibrating.
            reference = tone(current, ref)[-1]
            for method, divisor in zip(METHODS, (rms, fixed, reference), strict=True):
                audio = apply_level(wave.copy(), divisor, current, gate, False) * INPUT_GAIN
                yield case, method, side, audio, dict(gateFrames=gate, rawRms=float(rms),
                                                      divisor=float(divisor))


def run(directory):
    sounds = {}
    peaks = {}
    report = dict(rate=RATE, seed=SEED, inputGain=INPUT_GAIN, prefixFrames=PREFIX, cases={})
    for case, method, side, audio, info in generate():
        name = f"{case}-{method}-{side}.wav"
        path = directory / name
        stats = write_checked(path, audio)
        digest = stats["sha256"]
        if digest not in sounds:
            sounds[digest] = base64.b64encode(path.read_bytes()).decode("ascii")
            # Ten milliseconds per column, using the same scale for every take.
            peaks[digest] = np.max(abs(audio).reshape(-1, RATE//100, 2), axis=(1, 2)).round(7).tolist()
        row = report["cases"].setdefault(case, {}).setdefault(method, {})
        row[side] = dict(file=name, **info, **stats)
        if side == "B":
            a, b = (sf.read(directory / row[s]["file"])[0] for s in "AB")
            rms_a, rms_b = (np.sqrt(np.mean(x[:PREFIX]**2)) for x in (a, b))
            n = min(len(a), len(b))
            different = np.flatnonzero(np.any(a[:n] != b[:n], axis=1))
            row["firstChangedFrame"] = int(different[0]) if different.size else n
            row["prefixDb"] = float(20 * np.log10(rms_b / rms_a))
    (directory / "report.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n")
    page = (ROOT / "gain.html").read_text()
    data = json.dumps(dict(**report, sounds=sounds, peaks=peaks), allow_nan=False)
    (directory / "listen.html").write_text(page.replace("/*__DATA__*/null", data))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for WAV files, report and listening page")
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Choose a new output directory")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        stage = Path(tmp)
        report = run(stage)
        args.output.mkdir()
        for file in stage.iterdir():
            file.rename(args.output / file.name)
    print(json.dumps(dict(page=str(args.output / "listen.html"), prefixDb={
        case: {k: row["prefixDb"] for k, row in methods.items()}
        for case, methods in report["cases"].items()}), indent=2))


if __name__ == "__main__":
    main()
