"""Player-independent, in-memory stereo preview. One score or one A/B pair."""
from collections import namedtuple
from dataclasses import dataclass
import json
from time import perf_counter

import numpy as np

import pluck
from lab import beat


FIELDS = ("identity", "start", "gate", "release", "engine", "pitch", "velocity", "params",
          "sustain", "legato", "gain")
Signature = namedtuple("Signature", FIELDS)


def signature(voice):
    # Capture mutable metadata by value. Frame positions are absolute within a
    # stem, whereas Voice.inputs() describes the isolated waveform.
    ref, engine, hz, velocity, params, gate, size, sustain, joined, gain = voice.inputs()
    return Signature(json.dumps(ref, sort_keys=True), voice.start, gate, size - gate - sustain,
                     engine, hz, velocity, json.dumps(params, sort_keys=True), sustain, joined, json.dumps(gain))


@dataclass(eq=False, frozen=True)
class Stem:
    inputs: tuple
    samples: np.ndarray


@dataclass(frozen=True)
class Mix:
    stems: dict
    frames: int
    gain: float

    def mix(self, active, window=None):
        # The partner can ring longer. Pad this version to the same endpoint.
        start, end = window if window is not None else (0, self.frames)
        if window is not None and not 0 <= start < end <= 60 * pluck.RATE:
            raise ValueError("Invalid preview frame range")
        return accumulate(end-start, [s for k, s in self.stems.items() if k in active],
                          self.gain, offset=start)

    def __getitem__(self, name):
        """A scaled, zero-padded copy for inspecting an isolated track."""
        if name not in self.stems:
            raise KeyError(name)
        return self.mix({name})


def accumulate(frames, stems, gain=None, *, offset=0):
    """Keep scratch space bounded for both peak detection and scaled mixing."""
    block = 32768
    output = np.zeros((frames, 2), dtype=np.float32)
    temp = np.empty((min(block, frames), 2), dtype=np.float32)
    for stem in stems:
        samples = stem.samples[offset:offset+frames]
        for start in range(0, len(samples), block):
            part = samples[start:start + block]
            work = temp[:len(part)]
            if gain is None:
                np.abs(part, out=work)
            else:
                np.multiply(part, gain, out=work)
            output[start:start + len(part)] += work
    return output


def peak_bound(stems):
    # Conservative for any mute/solo configuration. Recompute on each changed
    # version, without ever modifying the cached unscaled buffers.
    length = max((len(s.samples) for s in stems.values()), default=0)
    total = accumulate(length, stems.values())
    return float(total.max(initial=0))


def group_voices(result, bpm, names, *, streaming=False):
    voices, frames = pluck.plan(result, bpm, streaming=streaming)
    groups = {name: [] for name in sorted(set(names))}
    for voice, name in zip(voices, names, strict=True):
        if voice is not None:
            groups[name].append(voice)
    return groups, frames


def project_tracks(result):
    """Match the terminal's stable ordering for project-mode offline probes."""
    events = sorted(result["events"], key=lambda e: beat(e["effective"]["at"]))
    return dict(result, events=events), [e["inherited"]["track"] for e in events]


def changes(previous, inputs):
    if previous is None:
        return ["new"]
    if len(previous.inputs) != len(inputs):
        return ["voice-count"]
    return sorted({field for old, new in zip(previous.inputs, inputs, strict=True)
                   for field, a, b in zip(FIELDS, old, new, strict=True) if a != b})


def changed_window(old, inputs):
    """An unchanged prefix and suffix have the same summation order.

    Include both old and new extents. Removing or moving a note must erase its
    old tail too. Separate edits may conservatively share a single window.
    """
    common = min(len(old), len(inputs))
    left = right = 0
    while left < common and old[left] == inputs[left]:
        left += 1
    while right < common - left and old[-1-right] == inputs[-1-right]:
        right += 1
    changed = old[left:len(old)-right] + inputs[left:len(inputs)-right]
    start = min((row.start for row in changed), default=0)
    end = max((row.start + row.gate + row.sustain + row.release for row in changed), default=0)
    return start, end


def synthesize(voices, previous, window):
    frames = max((v.end for v in voices), default=0)
    start, end = window
    samples = np.zeros((frames, 2), dtype=np.float32)
    if previous is not None:
        # Copy only untouched bytes. Subtracting old waveforms from a rounded
        # mix would accumulate error on successive edits.
        overlap = min(frames, len(previous.samples))
        prefix = min(start, overlap)
        samples[:prefix] = previous.samples[:prefix]
        samples[end:overlap] = previous.samples[end:overlap]
    count = 0
    for v in voices:
        a, b = max(v.start, start), min(v.end, end)
        if a < b:
            # Start each oscillator, filter and delay at its own original onset.
            samples[a:b] += v.sound()[a-v.start:b-v.start]
            count += 1
    samples.flags.writeable = False
    return samples, count


@dataclass(frozen=True)
class Version:
    key: str
    stems: dict
    frames: int
    peak: float


def plan_version(result, bpm, names, old):
    if result["issues"]:
        raise ValueError(result["issues"])
    # A repeated mix can skip planning, but not on object identity alone.
    notes = [(e["ref"], e["effective"], e["muted"]) for e in result["events"]]
    clock = bpm.key() if isinstance(bpm, pluck.TempoMap) else bpm
    key = json.dumps((clock, result["length"], names, notes), allow_nan=False)
    for version in old:
        if version.key == key:
            return key, version.frames, version.stems
    groups, frames = group_voices(result, bpm, names)
    return key, frames, groups


def render_version(plan, previous):
    key, frames, groups = plan
    stems, rows = {}, {}
    for name, group in groups.items():
        if isinstance(group, Stem):
            stem = group
        else:
            inputs = tuple(signature(v) for v in group)
            candidates = [v.stems[name] for v in previous if name in v.stems]
            stem = next((s for s in candidates if s.inputs == inputs), None)
            if stem is None:
                prior = candidates[0] if candidates else None
                window = changed_window(prior.inputs if prior else (), inputs)
                samples, count = synthesize(group, prior, window)
                stem = Stem(inputs, samples)
                rows[name] = dict(action="rendered", reasons=changes(prior, inputs),
                                  voices=len(inputs), synthesized=count, window=window)
        if name not in rows:
            rows[name] = dict(action="reused", reasons=[], voices=len(stem.inputs), synthesized=0)
        stems[name] = stem
    # Equality compares stem identities, never NumPy arrays.
    peak = next((v.peak for v in previous if v.stems == stems), None)
    if peak is None:
        peak = peak_bound(stems)
    return Version(key, stems, frames, peak), dict(frames=frames, tracks=rows, peakBound=peak)


class StemCache:
    """Single worker. Build locally so a failed render keeps the last good set."""

    def __init__(self):
        self.versions = []
        self.context = None
        self.report = None

    def prepare(self, result, bpm, names, *, partner=None):
        """partner, if given, is (other result, other track names) or adds its own clock."""
        start = perf_counter()
        scores = [(result, names, bpm)]
        if partner is not None:
            scores.append((*partner, bpm) if len(partner) == 2 else partner)
        context = (pluck.RATE, pluck.SEED)
        old = self.versions if context == self.context else []
        plans = [plan_version(score, bpm, routing, old) for score, routing, bpm in scores]
        planned = perf_counter()
        versions, reports = [], []
        for plan in plans:
            version, report = render_version(plan, old + versions)
            versions.append(version)
            reports.append(report)
        gain = np.float32(.65 / max(.65, max(v.peak for v in versions)))
        unique = {s for v in versions for s in v.stems.values()}
        report = dict(current=reports[0], partner=reports[1] if partner is not None else None,
                      gain=float(gain), sampleBytes=sum(s.samples.nbytes for s in unique),
                      planMs=1000*(planned-start), prepareMs=1000*(perf_counter()-start))
        self.versions, self.context, self.report = versions, context, report
        return Mix(versions[0].stems, versions[0].frames, gain)
