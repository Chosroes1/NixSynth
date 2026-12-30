"""Opt-in, bounded block export for ordinary projects. No stem or master arrays."""
from fractions import Fraction
import hashlib
from pathlib import Path
import re
import tempfile

import numpy as np
import soundfile as sf

from blocks import BlockRenderer
from pluck import RATE, SEED, frame
from production import INPUT_GAIN
from stems import project_tracks

BLOCK = 4096


def interval(clock, frames, *, seconds=None, beats=None, indices=None):
    def endpoint(text):
        if indices is not None:
            if not re.fullmatch(r"[0-9]{1,12}", text):
                raise ValueError("Expected a nonnegative frame index")
            return int(text)
        if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,12}|/[1-9][0-9]{0,11})?", text):
            raise ValueError("Expected nonnegative seconds or beats, e.g. 60.25 or 241/4")
        value = Fraction(text)
        return frame(value, clock) if beats is not None else round(value * RATE)

    pair = seconds or beats or indices
    if pair is None:
        return 0, frames
    start = endpoint(pair[0])
    stop = frames if pair[1] == "end" else endpoint(pair[1])
    if not 0 <= start < stop <= frames:
        raise ValueError(f"Expected 0 <= start < stop <= {frames} frames, got [{start}, {stop})")
    return start, stop


def peak_of(block):
    peak = float(np.max(np.abs(block)))
    if not np.isfinite(peak):
        raise ValueError("Non-finite stream")
    return peak


def write_blocks(path, blocks, count, gain):
    # Read each written block while its source is still in memory. Verify that
    # the closed WAV decodes to those same samples before publishing it.
    expected = hashlib.sha256()
    cursor = 0
    with sf.SoundFile(path, "w+", RATE, 2, subtype="PCM_24") as output:
        for block in blocks:
            samples = block if gain == 1 else block * gain
            if peak_of(samples) >= 1:
                raise ValueError("Clipping stream. Reduce mix levels.")
            output.write(samples)
            output.seek(cursor)
            decoded = output.read(len(samples), always_2d=True)
            if (decoded.shape != samples.shape or not np.isfinite(decoded).all()
                    or np.max(np.abs(decoded - samples)) > 2**-23):
                raise ValueError("Invalid WAV sample readback")
            expected.update(decoded)
            cursor += len(samples)
            output.seek(cursor)

    actual = hashlib.sha256()
    power = np.zeros(2)
    peak = 0.
    with sf.SoundFile(path) as audio:
        if (cursor != count or audio.frames != count or audio.samplerate != RATE or audio.channels != 2
                or audio.format != "WAV" or audio.subtype != "PCM_24"):
            raise ValueError("Invalid WAV header or frame count")
        for block in audio.blocks(blocksize=BLOCK, always_2d=True):
            actual.update(block)
            peak = max(peak, peak_of(block))
            power += np.sum(block**2, axis=0)
    if actual.digest() != expected.digest() or peak >= 1:
        raise ValueError("Invalid final WAV readback")
    digest = hashlib.sha256()
    with path.open("rb") as wav:
        for chunk in iter(lambda: wav.read(1 << 16), b""):
            digest.update(chunk)
    return dict(frames=count, peak=peak, rms=np.sqrt(power/count).tolist(),
                sha256=digest.hexdigest())


def export(result, clock, mix, path, **bounds):
    if path.is_symlink() or path.exists():
        raise FileExistsError(f"Choose a new output file: {path}")
    if mix:
        score, names = project_tracks(result)
    else:
        # One common bus preserves direct render's original event order.
        score, names = result, ["dry"] * len(result["events"])
    stream = BlockRenderer(score, clock, names, gain=INPUT_GAIN if mix else 1,
                           mix=mix, streaming=True)
    start, stop = interval(clock, stream.frames, **bounds)
    if start == stop:
        raise ValueError("Empty project")
    report = dict(rate=RATE, seed=SEED, startFrame=start, stopFrame=stop,
                  totalFrames=stream.frames, tailFrames=stream.tail, blockFrames=BLOCK)
    gain = 1.
    scanned_bytes = 0
    try:
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp, np.errstate(over="raise", invalid="raise"):
            stage = Path(tmp) / "stream.wav"
            if mix:
                report.update(inputGain=INPUT_GAIN, bus=mix.output)
            else:
                peak = max(peak_of(block) for block in stream.blocks(BLOCK))
                if not peak:
                    raise ValueError("Silent result")
                gain = .85 / peak
                scanned_bytes = stream.max_voice_bytes
                report.update(normalizationGain=gain, scannedFrames=stream.frames)
            stats = write_blocks(stage, stream.blocks(BLOCK, start, stop), stop-start, gain)
            if not stats["peak"] and start == 0 and stop == stream.frames:
                raise ValueError("Silent result")
            report.update(stats, resumeFrame=stream.resume_frame, renderedVoices=stream.rendered,
                          maxVoiceBytes=max(scanned_bytes, stream.max_voice_bytes))
            path.hardlink_to(stage)
    except (FloatingPointError, sf.LibsndfileError) as exc:
        raise ValueError(f"Streaming WAV export failed: {exc}") from exc
    return report
