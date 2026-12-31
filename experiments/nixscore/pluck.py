"""Offline voices and reproducible A/B mixes for the NixScore studies."""

from dataclasses import dataclass
from fractions import Fraction
from itertools import zip_longest
import hashlib
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import soundfile as sf

import graph
from expression import phrasing, shape
from pitch_motion import motion, oscillator, validate_range
from tuning import frequency, validate_tuning
from tempo_map import TempoMap, clock_for


RATE = 44100
RELEASE = Fraction(3, 10)
DEFAULT_ATTACK = .00085
DEFAULT_HARMONICS = 40
SEED = 712

# Only the opt-in block exporter accepts longer timelines. It still synthesizes
# whole notes (including pedal and release), and keeps score metadata in memory.
STREAM_EVENTS = 32768
STREAM_SECONDS = 1200
VOICE_SECONDS = 12
TOTAL_VOICE_SECONDS = 7200


class OfflineDurationError(ValueError):
    """The ordinary render exceeds its duration limit at the current tempo."""


def beats(q):
    return Fraction(q["num"], q["den"])


def frame(at, bpm):
    # Round absolute positions, never the duration of a grid cell.
    if isinstance(bpm, TempoMap):
        return round(bpm.seconds(at) * RATE)
    return round(at * 60 * RATE / bpm)


def release_seconds(params):
    release = params.get("release", float(RELEASE))
    if type(release) not in (int, float) or not .01 <= release <= 4:
        raise ValueError("Expected 0.01 to 4 seconds of release")
    return release


def frame_bounds(note, bpm, playing):
    start = beats(note["at"])
    if playing is None and ("touch" in note or "sustainPedal" in note):
        playing, = phrasing([dict(effective=note, muted=False)])
    off = beats(playing["keyOff"]) if playing else start + beats(note["duration"])
    end = beats(playing["releaseAt"]) if playing else off
    release = release_seconds(note["params"])
    release_at = frame(end, bpm)
    return frame(start, bpm), frame(off, bpm), release_at, release_at + round(release * RATE)


def bounds(note, bpm, playing=None):
    """Compatibility view. Pass the resolved playing row for linked notes."""
    start, off, _, end = frame_bounds(note, bpm, playing)
    return start, off, end


def validate(note, ref, gate):
    params = note["params"]
    engine = note.get("engine", "pluck")
    if engine not in ("pluck", "reed", "kick", "snare", "hat", "table", "graph"):
        raise ValueError(f"Unknown engine at {ref}")
    required = {"pick", "pan", "decay"}
    allowed = required | {"attack", "release"}
    if engine in ("pluck", "reed"):
        allowed.add("harmonics")
    if engine == "graph":
        required.update(("attack", "release", "graph"))
        allowed.add("graph")
        graph.validate(params.get("graph"), RATE)
        if any(node["op"] == "curve" for node in params["graph"]["nodes"]):
            allowed.add("curve")
            graph.validate_curve(params.get("curve"))
    if engine == "table":
        allowed.add("cycle")
        cycle = params.get("cycle")
        if (not isinstance(cycle, list) or not 8 <= len(cycle) <= 256
                or not all(type(x) in (int, float) and -1 <= x <= 1 for x in cycle)
                or max(cycle) == min(cycle)):
            raise ValueError(f"Expected 8–256 nonconstant cycle samples in [-1,1] at {ref}")
    if not required <= params.keys() <= allowed:
        raise ValueError(f"Invalid {engine} parameter set at {ref}")
    harmonics = params.get("harmonics", DEFAULT_HARMONICS)
    if type(harmonics) is not int or not 1 <= harmonics <= 80:
        raise ValueError(f"Invalid harmonics at {ref}")
    pick, pan, decay = params["pick"], params["pan"], params["decay"]
    attack = params.get("attack", DEFAULT_ATTACK)
    values = [pick, pan, decay, note["pitch"], note["velocity"], attack]
    if not all(type(v) in (float, int) and math.isfinite(v) for v in values):
        raise ValueError(f"Non-numeric pluck parameter at {ref}")
    if not (0 < pick < 1 and -1 <= pan <= 1 and 0.001 <= decay <= 60
            and 0 <= note["velocity"] <= 1 and 0 <= note["pitch"] <= 127 and gate >= 1
            and 0 <= attack <= 2):
        raise ValueError(f"Out of range pluck parameter at {ref}")
    validate_tuning(note, ref)
    validate_range(note, ref)
    if "handwriting" in note:
        noise_identity(note, ref)


def noise_identity(note, ref):
    """Only the opt-in handwriting study supplies a separate attack key."""
    study = note.get("handwriting")
    if not isinstance(study, dict) or study.get("_type") != "nixscore-handwriting-1":
        return ref
    key = study.get("noiseKey")
    if not isinstance(key, str) or not key:
        raise ValueError(f"Expected a nonempty attack noise key at {ref}")
    return dict(path=ref["path"], pattern=ref["pattern"], attack=key)


def synthesize(note, ref, gate, size, *, sustain=0, joined=False):
    """Gate ends at key-up. Sustain delays the instrument's release only."""
    validate(note, ref, gate)
    params = note["params"]
    if note.get("engine") == "graph":
        pick, pan = params["pick"], params["pan"]
        freq = frequency(note)
        cycles, _ = oscillator(note, gate, size, RATE)
        dry, left, right = graph.execute(params, RATE, gate+sustain, size, freq, cycles=cycles)
        stereo = (1-pick) * dry[:, None] + pick * np.column_stack((left, right))
        # Leave gain fixed across A/B. Fade the truncated feedback tail.
        tail = min(size, round(.005*RATE))
        stereo[-tail:] *= np.linspace(1, 0, tail)[:, None]
        angle = (pan + 1) * np.pi / 4
        stereo = stereo * note["velocity"] * np.array([np.cos(angle), np.sin(angle)])
        return shape(stereo, note.get("touch", {}).get("gain"), gate, joined, RATE)
    wave, rms = mono_voice(note, ref, gate, size, sustain=sustain, joined=joined)
    return apply_level(wave, rms, note, gate, joined)


def mono_voice(note, ref, gate, size, *, sustain=0, joined=False):
    """Unscaled, enveloped samples and pedal-up RMS for a validated non-graph voice."""
    params = note["params"]
    pick, decay = params["pick"], params["decay"]
    freq = frequency(note)
    cycles, peak_hz = oscillator(note, gate, size, RATE)
    t = np.arange(size) / RATE
    # Per-event noise stays unchanged if unrelated voices are added or reordered.
    identity = json.dumps([SEED, noise_identity(note, ref)], sort_keys=True).encode()
    seed = int.from_bytes(hashlib.sha256(identity).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(size)
    engine = note.get("engine", "pluck")
    if engine == "table":
        # Nix samples one cycle; use its complex Fourier coefficients so
        # transposition can omit partials above Nyquist without resampling.
        cycle = params["cycle"]
        spectrum = np.fft.rfft(cycle) / len(cycle)
        wave = np.zeros_like(t)
        for n, coefficient in enumerate(spectrum[1:], 1):
            if n * peak_hz >= RATE / 2:
                break
            if abs(coefficient) < 1e-10:
                continue
            scale = 1 if 2*n == len(cycle) else 2
            phase = (2*np.pi*n*freq*t if cycles is None else 2*np.pi*n*cycles) + np.angle(coefficient)
            wave += scale * abs(coefficient) * np.sinc(n*pick/2) * np.cos(phase)
        wave *= np.exp(-t/decay)
    elif engine in ("pluck", "reed"):
        wave = np.zeros_like(t)
        for n in range(1, params.get("harmonics", DEFAULT_HARMONICS)+1):
            stretch = 1 + 0.000012 * (n * n - 1)
            partial = peak_hz * n * stretch
            if partial >= RATE / 2:
                break
            weight = np.sin(np.pi * n * pick) / n**1.24
            if engine == "reed":
                weight *= 1 if n % 2 else .18
            phase = 2 * np.pi * partial * t if cycles is None else 2 * np.pi * n * stretch * cycles
            wave += weight * np.sin(phase) * np.exp(-t * (1 + 0.19 * n) / decay)
        if not joined:
            wave += 0.075 * noise * np.exp(-t / 0.004)
    else:
        # Percussion shares the same time, identity and level contracts.
        # For these voices the pick control sets the amount of transient.
        if engine == "kick":
            if cycles is None:
                phase = 2*np.pi*freq*(t + .035*(1-np.exp(-t/.014)))
            else:
                # Integrate the voice's own attack sweep on top of the bend.
                phase = 2*np.pi*np.cumsum(np.diff(cycles, prepend=0) *
                                          (1 + 2.5*np.exp(-t/.014)))
            wave = np.sin(phase) + pick*noise*np.exp(-t/.003)
        elif engine == "snare":
            wave = np.sin(2*np.pi*freq*t if cycles is None else 2*np.pi*cycles)*np.exp(-t/.044) + pick*2*noise
        else:
            wave = np.diff(noise, prepend=0) + pick*np.sin(2*np.pi*freq*t if cycles is None else 2*np.pi*cycles)
        wave *= np.exp(-t/decay)
    attack = params.get("attack", DEFAULT_ATTACK)
    if attack:
        wave *= 1 - np.exp(-t / attack)
    # Preserve the historical implicit envelope at 0.3 s, including when
    # explicitly written. Keep every other release setting unchanged.
    release = release_seconds(params)
    tau = .038 if release == float(RELEASE) else release/8
    tail = np.exp(-t[:size - gate - sustain] / tau)
    fade = np.linspace(1, 0, 256)
    # Normalize against the same key with the pedal up. A future pedal
    # release must not rescale the attack or cancel a quiet gain curve.
    reference = wave[:-sustain].copy() if sustain else wave
    reference[gate:] *= tail
    reference[-256:] *= fade
    if sustain:
        wave[gate+sustain:] *= tail
        wave[-256:] *= fade
    rms = np.sqrt(np.mean(reference**2))
    if rms < 1e-12:
        raise ValueError(f"No audible partials at {ref}")
    return wave, rms


def apply_level(wave, rms, note, gate, joined):
    """Scale a fresh mono buffer in place before pan and performance controls."""
    wave *= 0.14 * note["velocity"] / rms
    pan = note["params"]["pan"]
    angle = (pan + 1) * np.pi / 4
    stereo = wave[:, None] * np.array([np.cos(angle), np.sin(angle)])
    return shape(stereo, note.get("touch", {}).get("gain"), gate, joined, RATE)


@dataclass(frozen=True)
class Voice:
    start: int
    off: int
    end: int
    note: dict
    ref: dict
    sustain: int = 0
    joined: bool = False

    @property
    def release(self):
        return self.off + self.sustain

    def inputs(self):
        # Include key-up separately even when the pedal fixes the same end.
        pitch = frequency(self.note)
        if motion(self.note):
            pitch = (pitch, json.dumps(motion(self.note), sort_keys=True))
        return (noise_identity(self.note, self.ref), self.note.get("engine", "pluck"),
                pitch, self.note["velocity"], self.note["params"],
                self.off - self.start, self.end - self.start, self.sustain, self.joined,
                self.note.get("touch", {}).get("gain"))

    def sound(self):
        return synthesize(self.note, self.ref, self.off - self.start, self.end - self.start,
                          sustain=self.sustain, joined=self.joined)


def voice_for(event, bpm, playing):
    note = event["effective"]
    start, off, release, end = frame_bounds(note, bpm, playing)
    return Voice(start, off, end, note, event["ref"], release-off, bool(playing and "legatoFrom" in playing))


def plan(result, bpm, *, annotate=False, streaming=False):
    if result["issues"]:
        raise ValueError(result["issues"])
    voices = []
    length = frame(beats(result["length"]), bpm)
    events = result["events"]
    if streaming and len(events) > STREAM_EVENTS:
        raise ValueError(f"Streaming limited to {STREAM_EVENTS} events")
    total = 0
    for event, playing in zip(events, phrasing(events), strict=True):
        voice = voice_for(event, bpm, playing)
        validate(voice.note, voice.ref, voice.off - voice.start)
        if annotate and playing:
            event["playing"] = dict(playing, frames=dict(start=voice.start, keyOff=voice.off,
                                                         releaseAt=voice.release, end=voice.end))
        if event["muted"]:
            voices.append(None)
            continue
        if streaming:
            size = voice.end - voice.start
            if size > VOICE_SECONDS * RATE:
                raise ValueError(f"Streaming voice exceeds {VOICE_SECONDS} s at {voice.ref}")
            total += size
            if total > TOTAL_VOICE_SECONDS * RATE:
                raise ValueError(f"Streaming exceeds {TOTAL_VOICE_SECONDS} total voice seconds")
        voices.append(voice)
        length = max(length, voice.end)
    if streaming and length > STREAM_SECONDS * RATE:
        raise ValueError(f"Streaming timeline exceeds {STREAM_SECONDS} s")
    if not streaming and length > 60 * RATE:
        raise OfflineDurationError("This offline study is limited to 60 s")
    return voices, length


def render(result, bpm):
    voices, length = plan(result, bpm)
    audio = np.zeros((length, 2))
    for voice in voices:
        if voice:
            audio[voice.start:voice.end] += voice.sound()
    return audio


def render_pair(study):
    """Share synthesis between two passes without a persistent sample cache."""
    left, left_length = plan(study["before"], clock_for(study, before=True))
    right, right_length = plan(study["after"], clock_for(study))
    before = np.zeros((max(left_length, right_length), 2))
    after = np.zeros_like(before)
    reused = 0
    # Matching order is a fast path only. Reordering safely loses reuse.
    for a, b in zip_longest(left, right):
        if a:
            sound = a.sound()
            before[a.start:a.end] += sound
        if b:
            if a and a.inputs() == b.inputs():
                reused += 1
            else:
                sound = b.sound()
            after[b.start:b.end] += sound
    return before, after, reused


def write_checked(path, audio):
    sf.write(path, audio, RATE, subtype="PCM_24")
    data, rate = sf.read(path, always_2d=True)
    peak = float(np.max(np.abs(data)))
    rms = np.sqrt(np.mean(data**2, axis=0))
    if (rate != RATE or data.shape != audio.shape or not np.isfinite(data).all()
            or not 0 <= peak < 1
            or np.max(np.abs(data - audio)) > 2**-23):
        raise AssertionError(f"Invalid WAV readback: {path}")
    return dict(frames=len(data), peak=peak, rms=rms.tolist(),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def compare(study, directory, *, match_rms=False, pair=None):
    before, after, reused = render_pair(study) if pair is None else pair
    if match_rms:
        rms_a, rms_b = (np.sqrt(np.mean(x*x)) for x in (before, after))
        if min(rms_a, rms_b) < 1e-10:
            raise ValueError("RMS matching requires two audible signals")
        after *= rms_a / rms_b
    delta = after - before
    if not np.any(delta):
        raise ValueError("A and B are identical. No comparison to export")
    gain = 0.85 / max(np.max(np.abs(signal)) for signal in (before, after, delta))
    if pair is not None:
        # Preserve a project's fixed level unless the difference needs headroom.
        gain = min(1., float(gain))
    directory.mkdir(exist_ok=True, parents=True)
    changed = np.flatnonzero(np.any(delta != 0, axis=1))
    stats = dict(reusedVoices=reused, rate=RATE, bpm=study["bpm"], seed=SEED, gain=float(gain),
                 firstChangedFrame=int(changed[0]), lastChangedFrame=int(changed[-1]))
    if match_rms:
        stats["rmsGainB"] = float(rms_a / rms_b)
    signals = {"A": before, "B": after, "B-minus-A": delta}
    # Validate all three files before publishing any. Never overwrite an export.
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        publish = []
        for name, signal in signals.items():
            stage = Path(tmp) / f"{name}.wav"
            dest = directory / stage.name
            stats[name] = write_checked(stage, signal * gain)
            if name == "B-minus-A" and stats[name]["peak"] == 0:
                raise ValueError("Difference is below the output resolution")
            if dest.is_symlink() or dest.exists():
                if (dest.is_symlink() or not dest.is_file() or dest.stat().st_size != stage.stat().st_size
                        or dest.read_bytes() != stage.read_bytes()):
                    raise FileExistsError(f"Choose a new output directory. Different file at {dest}")
            else:
                publish.append((stage, dest))
        for stage, dest in publish:
            dest.hardlink_to(stage)
    return stats
