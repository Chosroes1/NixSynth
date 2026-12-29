"""Opt-in monophonic channel bend export. All offsets use cents."""
from fractions import Fraction
import math

import mido
import numpy as np

from pitch_motion import extent, motion, offsets
from tempo_map import TempoMap
from tuning import equal_hz, frequency

STEP = 200 / 8192
MAX_TICKS = 200000


def quantize(note, ref, start, end, clock, ppq):
    """Choose one key for the complete envelope, never clip a wheel value."""
    m = motion(note)
    anchor = 69 + 12 * math.log2(frequency(note) / 440)
    lo, hi = extent(m)
    key = round(anchor + (lo + hi)/200)
    # Preserve even sub-ulp differences on the projected key axis.
    standard = equal_hz(key)
    base = 1200 * math.log1p((frequency(note)-standard)/standard) / math.log(2)
    if not 0 <= key <= 127 or base+lo < -200 or base+hi > 8191*STEP:
        raise ValueError(f"Pitch curve outside ±2 semitone bend range at {ref}. Use WAV")
    hold = 0.
    if m:
        if isinstance(clock, TempoMap):
            origin = clock.seconds(Fraction(start, ppq))
            seconds = np.array([float(clock.seconds(Fraction(t, ppq))-origin)
                                for t in range(start, end+1)])
        else:
            seconds = np.arange(end-start+1) * (60 / clock / ppq)
        duration = seconds[-1]
        if duration <= 0 or np.any(np.diff(seconds) <= 0):
            raise ValueError(f"Invalid bend clock at {ref}")
        targets = base + offsets(m, seconds[:-1], duration)
        # Conservative bound between ticks for the ideal project clock.
        rate, depth = m["vibrato"]
        points = m["points"]
        slope = max(abs(b-a)/(y-x) for (x,a),(y,b) in zip(points, points[1:]))
        hold = (slope/duration + 2*math.pi*rate*depth) * np.diff(seconds).max()
        if not math.isfinite(hold):
            raise ValueError(f"Bend slope too steep at {ref}")
    else:
        targets = np.array([base])
    values = np.rint(targets / STEP).astype(int)
    error = float(np.max(abs(targets - values*STEP)))
    stats = dict(ref=ref, key=key, tick=start, endTick=end, maxQuantizationCents=error,
                 maxHoldAndQuantizationCents=float(hold+error))
    return values, stats


def encode(track, name, channel, rows, clock, ppq, report):
    if channel == 9:
        raise ValueError("Pitch bend on percussion channel 10 requires explicit routing")
    last = 0

    def emit(tick, kind, **args):
        nonlocal last
        track.append(mido.Message(kind, time=tick-last, channel=channel, **args))
        last = tick

    # RPN 0 coarse and fine pitch bend sensitivity, followed by RPN null.
    for control, value in [(101,0), (100,0), (6,2), (38,0), (101,127), (100,127)]:
        emit(0, "control_change", control=control, value=value)
    for start, end, velocity, note, ref in sorted(rows, key=lambda row: row[0]):
        if start < last:
            raise ValueError(f"Overlapping notes on bend channel for {name} at tick {start}")
        if end <= start:
            raise ValueError(f"Empty bend interval at {ref}")
        report["samples"] += end-start if motion(note) else 1
        if report["samples"] > MAX_TICKS:
            raise ValueError(f"More than {MAX_TICKS} bend samples. Use WAV")
        wheel, stats = quantize(note, ref, start, end, clock, ppq)
        report["notes"].append(stats)
        emit(start, "pitchwheel", pitch=int(wheel[0]))
        emit(start, "note_on", note=stats["key"], velocity=velocity)
        for i in np.flatnonzero(np.diff(wheel)) + 1:
            emit(start+int(i), "pitchwheel", pitch=int(wheel[i]))
        emit(end, "note_off", note=stats["key"], velocity=0)
        emit(end, "pitchwheel", pitch=0)
    return last
