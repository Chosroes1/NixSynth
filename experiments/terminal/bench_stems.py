"""Time Estuary preview preparation. No playback process or audio device."""
import argparse
from contextlib import ExitStack
from filecmp import cmp
import json
from pathlib import Path
import platform
from statistics import median
import sys
import tempfile
from time import perf_counter

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nixscore"))
from blocks import BlockRenderer
from evaluate import ROOT
from pluck import RATE, SEED
from project import Project, binding, select
from stems import project_tracks
from transport import Transport


TARGET = "lead/home/1/curve/land"


def estuary(production):
    return ROOT/"examples/estuary"/("production.nix" if production else "song.nix")


def run(production=False):
    project = Project(estuary(production))
    event = select(project.original["events"], TARGET)
    active = set(project.tracks)
    base, names = project_tracks(project.original)
    rows = []
    with ExitStack() as stack:
        def transport():
            player = Transport(project.bpm, 64, silent=True, mix=project.mix)
            player.temp = tempfile.TemporaryDirectory(prefix="nixsynth-stems-")
            stack.callback(player.temp.cleanup)
            return player

        cache = transport()
        cache.prepare(base, names, active)
        for v in range(46, 51):
            start = perf_counter()
            layer = [binding(event, {"set": {"velocity": v/100}})]
            result, names = project_tracks(project.resolve(layer)["after"])
            resolved = 1000*(perf_counter()-start)
            actual = cache.prepare(result, names, active)
            report = cache.report
            cold = transport()
            reference = cold.prepare(result, names, active)
            for name, stem in cache.cache[1].stems.items():
                np.testing.assert_array_equal(stem.samples, cold.cache[1].stems[name].samples)
            if not cmp(actual, reference, shallow=False):
                raise AssertionError("Incremental WAV differs from a fresh render")
            cache.prepare(result, names, active)
            if not cmp(actual, reference, shallow=False) or not cache.report["mixReused"]:
                raise AssertionError("Replay changed the WAV or missed the mix")
            data, rate = sf.read(actual, dtype="float32", always_2d=True)
            frames = report.get("mix", report["current"])["frames"]
            if (rate != RATE or data.shape != (frames, 2)
                    or not np.isfinite(data).all() or not 0 < np.abs(data).max() <= .65001):
                raise AssertionError("Invalid preview WAV")
            np.testing.assert_allclose(data, cache.last_mix[1], atol=2**-23, rtol=0)
            if project.mix:
                # Compare a third path with no stem cache or checkpoints.
                live = BlockRenderer(result, project.bpm, names, gain=report["gain"], mix=project.mix)
                np.testing.assert_array_equal(cache.last_mix[1], np.concatenate(list(live.blocks(997))))
                if not report["mix"]["resumeFrames"][0]:
                    raise AssertionError("Expected to recover earlier feedback history")
            tracks = report["current"]["tracks"]
            if [key for key,t in tracks.items() if t["action"] == "rendered"] != ["lead"]:
                raise AssertionError("Expected only the lead track to change")
            rows.append(dict(velocity=v/100, resolveMs=resolved, coldMs=cold.report["readyMs"],
                             editMs=report["readyMs"], repeatMs=cache.report["readyMs"],
                             report=report))
            del cold, data
    medians = {k:round(median(row[k] for row in rows), 2)
               for k in ("resolveMs", "coldMs", "editMs", "repeatMs")}
    return dict(project=project.id, target=TARGET, voices=len(names), bpm=project.bpm, seed=SEED, rate=RATE,
                python=platform.python_version(), numpy=np.__version__, soundfile=sf.__version__,
                medians=medians, identicalWav=True, trials=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production", action="store_true", help="Include the Enamel instrument and buses")
    print(json.dumps(run(parser.parse_args().production), indent=2, allow_nan=False))
