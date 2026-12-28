"""Check a block mix, or feed it directly to a bounded SDL3 queue."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter, sleep

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nixscore"))
from blocks import BlockRenderer
from evaluate import ROOT
from mixgraph import load_mix
from pluck import RATE, SEED
from project import Project
from stems import Mix, StemCache, project_tracks
from resident import ResidentOutput


def reference(result, bpm, names, render, cache):
    # Compute this only after the final block. No look-ahead at the peak.
    mix = cache.prepare(result, bpm, names)
    gain, delay = render.gain, render.delay
    if render.mix:
        return render.mix.from_stems(mix, gain)
    dry = Mix(mix.stems, mix.frames, gain).mix(set(names))
    if not delay:
        return dry
    output = np.zeros((len(dry)+delay, 2), dtype=np.float32)
    output[:len(dry)] = dry
    output[delay:] += np.float32(.25) * dry
    return output


def verify(render, size, result, bpm, names, stats, start):
    blocks = []
    for block in render.blocks(size):
        if not blocks:
            stats.update(firstMs=ms(start), firstVoices=render.rendered)
        blocks.append(block)
    stats.update(renderMs=ms(start), blocks=len(blocks))
    actual = np.concatenate(blocks)
    full_start = perf_counter()
    expected = reference(result, bpm, names, render, StemCache())
    stats["fullMs"] = ms(full_start)
    np.testing.assert_array_equal(actual, expected)
    peak = float(np.max(abs(actual)))
    if not np.isfinite(peak) or peak >= 1:
        raise ValueError("Invalid or clipping mix. Reduce --gain.")
    with tempfile.TemporaryDirectory(prefix="nixsynth-blocks-") as directory:
        path = Path(directory)/"blocks.wav"
        with sf.SoundFile(path, "w", RATE, channels=2, subtype="PCM_24") as target:
            for block in blocks:
                target.write(block)
        saved, rate = sf.read(path, always_2d=True)
        if rate != RATE or saved.shape != expected.shape:
            raise AssertionError("Invalid WAV format")
        np.testing.assert_allclose(saved, expected, atol=2**-23, rtol=0)
    stats.update(identicalSamples=True, verifiedWav=True, peak=peak)
    return actual


def verify_patch(project, render, size, expected, result, tracks):
    old, names = project_tracks(project.original)
    cache = StemCache()
    before = BlockRenderer(old, project.bpm, names, gain=render.gain, delay=render.delay,
                           mix=render.mix)
    baseline = reference(old, project.bpm, names, before, cache)
    # The full verification pass has already seen the revised score. Its
    # checkpoints would give an incremental run access to future information.
    render = BlockRenderer(result, project.bpm, tracks, gain=render.gain, delay=render.delay,
                           mix=render.mix)

    def copy_baseline():
        patched = np.zeros_like(expected)
        keep = min(len(patched), len(baseline))
        patched[:keep] = baseline[:keep]
        return patched

    start = perf_counter()
    intervals = before.affected(render)
    patched = copy_baseline()
    voices = 0
    for left, right in intervals:
        cursor = left
        for block in render.blocks(size, left, right):
            patched[cursor:cursor+len(block)] = block
            cursor += len(block)
        voices += render.rendered
    elapsed = ms(start)
    np.testing.assert_array_equal(patched, expected)
    report = dict(intervals=intervals, rebuiltFrames=sum(b-a for a,b in intervals),
                  voices=voices, patchMs=elapsed, identicalSamples=True)
    if render.mix:
        start = perf_counter()
        intervals = before.affected(render)
        mix = cache.prepare(result, project.bpm, tracks)
        patched = copy_baseline()
        for left, right in intervals:
            patched[left:right] = render.mix.from_stems(mix, render.gain, left, right)
        elapsed = ms(start)
        np.testing.assert_array_equal(patched, expected)
        rows = cache.report["current"]["tracks"]
        report["cached"] = dict(patchMs=elapsed, identicalSamples=True,
                                voices=sum(row["synthesized"] for row in rows.values()),
                                reused=sorted(k for k, row in rows.items() if row["action"] == "reused"))
    return report


def verify_seek(render, size, expected, result, bpm, names):
    left = render.dry_frames * 3 // 4
    right = min(left+RATE, render.frames)
    report = dict(start=left, end=right, checkpoints=len(render.snapshots),
                  bytes=render.snapshot_bytes)
    cold = BlockRenderer(result, bpm, names, gain=render.gain, mix=render.mix)
    for label, stream in (("cold",cold), ("warm",render)):
        start = perf_counter()
        part = np.concatenate(list(stream.blocks(size, left, right)))
        report[label] = dict(ms=ms(start), voices=stream.rendered, resume=stream.resume_frame)
        np.testing.assert_array_equal(part, expected[left:right])
    return dict(report, identicalSamples=True)


def ms(start):
    return round(1000*(perf_counter()-start), 3)


def feed(render, size, output, stats, start):
    """Two blocks of pre-roll, up to four queued. Flush only after the last."""
    submitted = empty = high = count = 0
    running = False
    peak = 0.
    deadline = perf_counter() + render.frames/RATE + 15

    def wait():
        if perf_counter() > deadline:
            raise TimeoutError("Audio queue stalled")
        sleep(.002)

    output.clear()
    for block in render.blocks(size):
        if not count:
            stats.update(firstMs=ms(start), firstVoices=render.rendered)
        level = float(np.max(abs(block)))
        if not np.isfinite(level) or level > .65:
            raise ValueError("Block exceeds preview headroom. Reduce --gain.")
        peak = max(level, peak)
        while running and output.remaining() + len(block) > 4*size:
            wait()
        if running and not output.remaining():
            empty += 1
        output.append(block)
        submitted += len(block)
        count += 1
        high = max(high, output.remaining())
        if submitted == render.frames:
            output.flush()
        if not running and (count == 2 or submitted == render.frames):
            output.resume()
            running = True
            stats.update(resumeMs=ms(start), prefillFrames=submitted,
                         prefillVoices=render.rendered)
    while output.remaining():
        wait()
    stats.update(drainedMs=ms(start), submittedFrames=submitted, peak=peak, blocks=count,
                 queueHighFrames=high, observedEmptyBeforeAppend=empty)


def run(args):
    load_start = perf_counter()
    project = Project(args.project)
    data = project.resolve(project.read(args.session))["after"]
    result, names = project_tracks(data)
    path = getattr(args, "mix", None)
    mix = load_mix(path, project.tracks, project.bpm) if path else project.mix
    stats = dict(project=project.id, output=args.output, rate=RATE, seed=SEED, block=args.block,
                 gain=args.gain, delay=args.delay, loadMs=ms(load_start))
    if mix:
        stats["mix"] = mix.describe()
    start = perf_counter()
    render = BlockRenderer(result, project.bpm, names, gain=args.gain, delay=args.delay, mix=mix,
                           checkpoints=args.output == "check")
    if not render.frames:
        raise ValueError("Empty playback interval")
    stats.update(frames=render.frames, planMs=ms(start))
    if args.output == "check":
        actual = verify(render, args.block, result, project.bpm, names, stats, start)
    else:
        output = ResidentOutput(args.output == "dummy")
        try:
            stats.update(driver=output.driver, deviceReadyMs=ms(start))
            feed(render, args.block, output, stats, start)
            # The device may still hold the last fragment after input drains.
            if args.output == "play":
                sleep(.1)
        finally:
            output.close()
    stats.update(renderedVoices=render.rendered, maxVoiceBytes=render.max_voice_bytes)
    if args.output == "check" and mix and mix.recurrent:
        stats["seek"] = verify_seek(render, args.block, actual, result, project.bpm, names)
    if args.output == "check" and args.session is not None:
        stats["patch"] = verify_patch(project, render, args.block, actual, result, names)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT/"examples/estuary/song.nix")
    parser.add_argument("--session", type=Path)
    parser.add_argument("--block", type=int, default=4096, help="Frames per block")
    parser.add_argument("--gain", type=float, default=.25, help="Fixed linear gain")
    routing = parser.add_mutually_exclusive_group()
    routing.add_argument("--mix", type=Path, help="Trusted Nix routing function")
    routing.add_argument("--delay", type=int, default=0, help="One echo after this many frames")
    parser.add_argument("--output", choices=("check", "dummy", "play"), default="check")
    args = parser.parse_args()
    if not 1 <= args.block <= RATE:
        parser.error("Use 1..44100 frames per block")
    try:
        print(json.dumps(run(args), indent=2, allow_nan=False))
    except (ValueError, OSError, FloatingPointError) as exc:
        parser.error(str(exc))
