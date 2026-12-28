"""Check direct Nix samples against the graph renderer and build a Glass A/B."""
import argparse
import json
from pathlib import Path
from tempfile import mkdtemp
from time import perf_counter

import numpy as np
import soundfile as sf

from evaluate import ROOT, evaluate
from graph import execute
from lab import address
from listen import bundle
from pluck import RATE, write_checked
from project import Project
from scratch import preview


def probe(params, hz, gate, size):
    settings = dict(params=params, rate=RATE, hz=hz, gate=gate, size=size)
    start = perf_counter()
    direct = np.array(evaluate("dsp/reference.nix", settings))
    mid = perf_counter()
    fast = execute(**settings)
    end = perf_counter()
    if direct.shape != (3, size) or not np.isfinite(direct).all() or not np.any(direct):
        raise AssertionError("Invalid Nix samples")
    np.testing.assert_allclose(direct, fast, rtol=0, atol=1e-10)
    return direct, dict(hz=hz, gate=gate, frames=size, nixWithJsonMs=round((mid-start)*1000, 2),
                        pythonMs=round((end-mid)*1000, 2), maxError=float(abs(direct-fast).max()))


def run(directory, prism=False):
    project = Project(ROOT/"examples"/("prism.nix" if prism else "glass.nix"))
    events = project.original["events"]
    params = events[0]["effective"]["params"]
    report = dict(rate=RATE, probes=[])
    for hz, gate, size in [(440., 2500, 8192), (293.664768, 11025, 30870)]:
        direct, metrics = probe(params, hz, gate, size)
        report["probes"].append(metrics)
    # Last probe includes the release. Publish the two processed taps directly.
    wet = direct[1:].T
    report["direct"] = write_checked(directory/"direct.wav", wet * (.75 / abs(wet).max()))
    targets = {address(e["ref"]) for e in events}
    tool = "fold" if prism else "dry"
    _, revised = preview(project, project.original, [], targets, tool=tool)
    project.save(directory/(tool+".json"), revised["changes"])
    if prism:
        folded = revised["after"]["events"][0]["effective"]["params"]
        _, metrics = probe(folded, 293.664768, 11025, 30870)
        report["fold"] = metrics
    bundle(directory, revised, match_rms=prism)
    a, b, delta = [sf.read(directory/f"{name}.wav", always_2d=True)[0]
                   for name in ("A", "B", "B-minus-A")]
    np.testing.assert_allclose(b-a, delta, atol=2**-23, rtol=0)
    if prism:
        np.testing.assert_allclose(np.mean(a*a), np.mean(b*b), atol=1e-8, rtol=0)
    report["mix"] = dict(notes=len(events), frames=len(a), tool=tool, matchRms=prism,
                         wetA=params["pick"], wetB=revised["after"]["events"][0]["effective"]["params"]["pick"],
                         rmsA=float(np.sqrt(np.mean(a*a))), rmsB=float(np.sqrt(np.mean(b*b))),
                         peak=float(max(abs(a).max(), abs(b).max())))
    with (directory/"report.json").open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2, allow_nan=False)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, nargs="?", help="new output directory")
    cli.add_argument("--prism", action="store_true", help="Compare two Nix transfer functions at equal RMS")
    args = cli.parse_args()
    path = args.directory
    if path:
        path.mkdir(parents=True)
    else:
        root = ROOT.parents[1]/"out"
        root.mkdir(exist_ok=True)
        path = Path(mkdtemp(prefix="prism-" if args.prism else "glass-", dir=root))
    print(json.dumps(dict(directory=str(path), **run(path, args.prism)), indent=2))
