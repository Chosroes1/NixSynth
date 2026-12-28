"""Build the phase-two listening examples into a new local directory."""
import argparse
import json
from pathlib import Path
from tempfile import mkdtemp

import numpy as np
import soundfile as sf

from evaluate import ROOT
from lab import address, changes
from listen import bundle
from midi_export import write_midi
from pluck import RATE, bounds
from project import Project, binding, repair, require_clean, select
from workbench import describe, write_mix


def listen(directory, project, layer, filename):
    directory.mkdir(exist_ok=True)
    session = directory/filename
    project.save(session, layer)
    study = project.resolve(project.read(session))
    require_clean(study)
    event, = [e for e in study["after"]["events"] if e["edit"]]
    bundle(directory, study)
    a, b, delta = [sf.read(directory/f"{name}.wav", always_2d=True)[0]
                   for name in ("A", "B", "B-minus-A")]
    np.testing.assert_allclose(b-a, delta, atol=2**-23, rtol=0)
    on, off, end = bounds(event["effective"], project.bpm)
    if np.any(delta[:on]) or np.any(delta[end:]) or not np.any(delta[off:end]):
        raise AssertionError("Changed samples must include the release and stay inside this voice")
    changed = np.flatnonzero(np.any(delta != 0, axis=1))
    return dict(title=project.title, target=address(event["ref"]), changes=changes(event),
                tracks=len(project.tracks), notes=len(study["after"]["events"]),
                frames=len(b), rate=RATE, peak=float(abs(b).max()),
                rms=np.sqrt(np.mean(b**2,axis=0)).tolist(),
                noteFrames=[on,off,end], changedInclusive=[int(changed[0]),int(changed[-1])])


def run(directory):
    cases = ROOT/"examples"
    revision = directory/"revision"
    revision.mkdir()
    old = Project(cases/"revision/old.nix")
    target = select(old.original["events"], "keys/intro/c/pulses/hit-4")
    old.save(revision/"old.json", [binding(target, {"set":{"velocity":.35}})])
    new = Project(cases/"revision/new.nix")
    layered = new.read(revision/"old.json")
    conflict = new.resolve(layered)
    report, = describe(conflict)
    if report["code"] != "reused-path" or any(e["edit"] for e in conflict["after"]["events"]):
        raise AssertionError("An edit reached the replacement occurrence")
    # This scripted choice is specific to these authored fixtures.
    desired = select(new.original["events"], "keys/bridge/c/pulses/hit-4")
    fixed = repair(layered, 0, desired)
    revised = listen(revision,new,fixed,"repaired.json")

    score = Project(cases/"estuary/song.nix")
    note = select(score.original["events"],"lead/home/1/curve/land")
    layer = [binding(note, {"set":{"velocity":.46,"params":{"pick":.31}}})]
    piece = directory/"estuary"
    music = listen(piece,score,layer,"home.json")
    midi = write_midi(score.resolve(layer),piece/"Estuary.mid")
    table = Project(cases/"cycle.nix")
    cycle = write_mix(table.resolve([]),directory/"cycle.wav")
    result = dict(conflict=report, repaired=revised, estuary=music, midi=midi, cycle=cycle)
    with (directory/"report.json").open("x", encoding="utf-8") as f:
        json.dump(result,f,indent=2,ensure_ascii=False)
        f.write("\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", help="new directory, default out/stage2-…")
    path = parser.parse_args().output
    if path:
        path.mkdir(parents=True,exist_ok=False)
    else:
        parent = ROOT.parents[1]/"out"
        parent.mkdir(exist_ok=True)
        path = Path(mkdtemp(prefix="stage2-",dir=parent))
    run(path)
    print(json.dumps(dict(output=str(path), report=str(path/"report.json"),
                          pages=[str(path/name/"listen.html") for name in ("revision","estuary")])))
