"""Deliberately lossy performance export for ordinary and timeline studies."""

from fractions import Fraction
import hashlib
from io import BytesIO

import mido

from midi_check import ticks, verify
import midi_bend
from pitch_motion import motion, validate_range
from tuning import midi_key, tuned
from tempo_map import TempoMap, rational, clock_for

PPQ = 480
RAMP_ERROR_US = 100
MAX_RAMP_STEPS = 8192
CHANNELS = {"lights": 0, "wood": 1}


class UnrepresentableMarker(ValueError):
    """The score can be rendered but this marker cannot be encoded in MIDI."""


def marker_tick(point):
    at = rational(point["at"])
    tick = at * PPQ
    if tick.denominator != 1:
        raise UnrepresentableMarker(f"Marker {point.get('id')} is off the {PPQ} PPQ grid")
    return int(tick)


def tempo_steps(clock, boundaries, stop):
    """Approximate elapsed time, including accumulated MIDI rounding error."""
    rows = []
    elapsed = Fraction(0)  # actual MIDI microseconds at the next interval start
    worst = count = 0
    curved = any(clock.ramps)

    def emit(i, start, end):
        nonlocal elapsed, worst, count
        ramp = clock.ramps[i]
        left, right = Fraction(start, PPQ), Fraction(end, PPQ)
        target = clock.seconds(right) * 1000000
        # Correct accumulated rounding at the next knot. Keep the old
        # rounded marker period on every constant segment.
        micros = (target-elapsed)/(right-left) if ramp else clock.periods[i]*1000000
        period = round(micros)
        if not 1 <= period <= 0xffffff:
            raise UnrepresentableMarker("Tempo outside MIDI range")
        finish = elapsed + (right-left)*period
        error = abs(finish-target)
        if ramp:
            # Error derivative = encoded period - 60e6 / BPM(q).
            # Each monotone segment has at most one interior extremum.
            peak = clock.positions[i] + ramp.offset_at_bpm(Fraction(60000000, period))
            if left < peak < right:
                actual = elapsed + (peak-left)*period
                error = max(error, abs(actual-clock.seconds(peak)*1000000))
            if error > RAMP_ERROR_US and end-start > 1:
                mid = (start+end)//2
                emit(i, start, mid)
                emit(i, mid, end)
                return
            count += 1
            if count > MAX_RAMP_STEPS:
                raise UnrepresentableMarker(f"More than {MAX_RAMP_STEPS} MIDI ramp steps. Use WAV")
        if curved and error > RAMP_ERROR_US:
            raise UnrepresentableMarker(
                f"MIDI timing error exceeds {RAMP_ERROR_US} us at ticks {start}–{end}. Use WAV")
        rows.append(dict(tick=start, micros=period, rounded=micros != period))
        elapsed = finish
        worst = max(worst, error)

    for i, start in enumerate(boundaries):
        end = boundaries[i+1] if i+1 < len(boundaries) else stop
        if end <= start:
            raise ValueError("Expected increasing tempo ticks inside the score")
        if not 1 <= round(clock.periods[i]*1000000) <= 0xffffff:
            raise UnrepresentableMarker("Tempo outside MIDI range")
        emit(i, start, end)
    timing = dict(tempos=rows)
    if curved:
        timing["approximation"] = dict(steps=count, limitUs=RAMP_ERROR_US, maxErrorUs=float(worst))
    return timing


def event_error_us(midi, clock):
    """Read the actual tempo messages and note boundaries back in tick order."""
    tick = elapsed = worst = 0
    period = 500000
    for event in mido.merge_tracks(midi.tracks):
        tick += event.time
        elapsed += event.time * period
        if event.type == "set_tempo":
            period = event.tempo
        elif event.type in ("note_on", "note_off", "end_of_track"):
            expected = clock.seconds(Fraction(tick, midi.ticks_per_beat))*1000000
            worst = max(worst, abs(Fraction(elapsed, midi.ticks_per_beat)-expected))
    return float(worst)


def conductor(study, span, stop=None):
    track = mido.MidiTrack([mido.MetaMessage("track_name", name=study["title"])])
    if "timeline" not in study:
        tempo = round(Fraction(60000000, study["bpm"]))
        track.append(mido.MetaMessage("set_tempo", tempo=tempo))
        track.append(mido.MetaMessage("time_signature", numerator=4, denominator=4))
        track.append(mido.MetaMessage("end_of_track", time=span))
        return track, {"tempoMicros": tempo}

    timeline = study["timeline"]
    clock = TempoMap(timeline["speeds"])
    boundaries = [marker_tick(point) for point in timeline["speeds"]]
    if boundaries[-1] >= span:
        raise ValueError("Marker outside score")
    timing = tempo_steps(clock, boundaries, span if stop is None else stop)
    changes = [(r["tick"], mido.MetaMessage("set_tempo", tempo=r["micros"]))
               for r in timing["tempos"]]
    previous = -1
    for point in timeline["signatures"]:
        tick = marker_tick(point)
        n, d = point["numerator"], point["denominator"]
        if (previous < 0 and tick != 0) or tick <= previous:
            raise ValueError("Expected increasing MIDI meter positions from zero")
        if (type(n) is not int or not 1 <= n <= 255
                or type(d) is not int or d <= 0 or d & (d-1) or d.bit_length() > 256):
            raise UnrepresentableMarker(f"Unrepresentable MIDI meter {n}/{d}")
        previous = tick
        changes.append((tick, mido.MetaMessage("time_signature", numerator=n, denominator=d)))
    if previous == -1:
        raise ValueError("Missing initial meter")
    last = 0
    for tick, event in sorted(changes, key=lambda row: row[0]):
        if not 0 <= tick < span:
            raise ValueError("Marker outside score")
        track.append(event.copy(time=tick-last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=span-last))
    return track, timing


def performance(study, *, bend=False):
    result = study["after"]
    if result["issues"]:
        raise ValueError(result["issues"])
    span = ticks(result["length"], PPQ)
    channels = CHANNELS
    if "tracks" in study:
        if len(study["tracks"]) > 16:
            raise ValueError("More than 16 tracks require explicit MIDI routing")
        channels = {name: i for i, name in enumerate(study["tracks"])}
    events = {name: [] for name in channels}
    rows = {name: [] for name in channels}
    bent = set()
    omitted = set()
    silent = 0
    for item in result["events"]:
        note, ref = item["effective"], item["ref"]
        if item["muted"] or note["velocity"] == 0:
            silent += 1
            continue
        name = note.get("track", ref["pattern"])
        if name not in channels:
            raise ValueError(f"No MIDI channel for {name}")
        if motion(note):
            if not bend:
                raise ValueError(f"Unrepresentable pitch motion at {ref}. Use WAV or midi --bend")
            validate_range(note, ref)
            omitted.add("continuous pitch motion")
        try:
            pitch = midi_key(note, ref)
        except ValueError:
            if not bend or not 0 <= note["pitch"] <= 127:
                raise
            pitch = None
        if motion(note) or pitch is None:
            bent.add(name)
        if tuned(note):
            omitted.add("pitchSource")
        if not 0 < note["velocity"] <= 1:
            raise ValueError(f"Unrepresentable velocity at {ref}")
        start = ticks(note["at"], PPQ)
        end = start + ticks(note["duration"], PPQ)
        velocity = max(1, round(note["velocity"] * 127))
        if bend:
            rows[name].append((start, end, velocity, note, ref))
        events[name].extend([(start, velocity, pitch), (end, 0, pitch)])
        omitted.update("params." + key for key in note["params"])
        if "engine" in note:
            omitted.add("engine")

    midi = mido.MidiFile(type=1, ticks_per_beat=PPQ)
    stop = max(span, max((at for track in events.values() for at, _, _ in track), default=0))
    markers, timing = conductor(study, span, stop)
    midi.tracks.append(markers)
    if "timeline" in study:
        omitted.update(("meter grouping", "marker identity", "marker binding"))
        if "approximation" in timing:
            omitted.add("continuous tempo curve")
        if any("pickup" in r or "short" in r or "q" in r for r in study["timeline"]["signatures"]):
            omitted.add("partial bar layout")
    approximation = dict(rangeSemitones=2, centsPerStep=midi_bend.STEP, samples=0, notes=[])
    for name, notes in events.items():
        track = mido.MidiTrack([mido.MetaMessage("track_name", name=name)])
        if name in bent:
            last = midi_bend.encode(track, name, channels[name], rows[name], clock_for(study), PPQ, approximation)
            track.append(mido.MetaMessage("end_of_track", time=max(0, span - last)))
            midi.tracks.append(track)
            continue
        active = set()
        last = 0
        # Release before retrigger at the same tick. Refuse ambiguous unisons.
        for at, velocity, pitch in sorted(notes):
            if velocity:
                if pitch in active:
                    raise ValueError(f"Overlapping MIDI pitch {pitch} in {name} at tick {at}")
                active.add(pitch)
            else:
                active.remove(pitch)
            kind = "note_on" if velocity else "note_off"
            track.append(mido.Message(kind, channel=channels[name], note=pitch,
                                      velocity=velocity, time=at - last))
            last = at
        track.append(mido.MetaMessage("end_of_track", time=max(0, span - last)))
        midi.tracks.append(track)
    report = dict(ppq=PPQ, **timing, channels=channels,
                  notes=sum(map(len, events.values())) // 2, skippedSilent=silent,
                  omitted=sorted(omitted) + ["identity", "transforms", "edit layer", "release tail"])
    if bent:
        report["bendApproximation"] = approximation
    return midi, report


def write_midi(study, path, *, bend=False):
    midi, report = performance(study, bend=bend)
    stream = BytesIO()
    midi.save(file=stream)
    encoded = stream.getvalue()
    verify(midi, mido.MidiFile(file=BytesIO(encoded)))
    if path.is_symlink() or path.exists():
        if (path.is_symlink() or not path.is_file() or path.stat().st_size != len(encoded)
                or path.read_bytes() != encoded):
            raise FileExistsError(f"Choose a new file. Different MIDI at {path}")
    else:
        with path.open("xb") as dest:
            dest.write(encoded)
    actual = mido.MidiFile(path)
    verify(midi, actual)
    if "approximation" in report:
        clock = TempoMap(study["timeline"]["speeds"])
        error = event_error_us(actual, clock)
        if error > RAMP_ERROR_US:
            raise ValueError("MIDI event timing failed readback")
        report["approximation"]["readbackMaxEventErrorUs"] = error
    return dict(report, sha256=hashlib.sha256(encoded).hexdigest())
