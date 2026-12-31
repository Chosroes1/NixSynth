"""Static pitch at the boundary between evaluated scores, audio and MIDI."""
import math

KEY_NAMES = ("C", "Cs", "D", "Ds", "E", "F", "Fs", "G", "Gs", "A", "As", "B")


def key_name(key):
    """Canonical lib.pitches identifier, independent of key signature or spelling."""
    return f"{KEY_NAMES[key % 12]}{key // 12 - 1}"


def tuned(note):
    source = note.get("pitchSource")
    return isinstance(source, dict) and source.get("_type") == "nixscore-pitch-1"


def equal_hz(key):
    return 440 * 2 ** ((key - 69) / 12)


def frequency(note):
    """Use exactly the same frequency for the oscillator and its cache key."""
    return note["frequencyHz"] if tuned(note) else equal_hz(note["pitch"])


def validate_tuning(note, ref):
    if tuned(note):
        hz = note.get("frequencyHz")
        if (type(hz) not in (int, float) or not 8 < hz < 13000
                or abs(69 + 12 * math.log2(hz / 440) - note["pitch"]) > 1e-10):
            raise ValueError(f"Inconsistent pitch and frequency at {ref}")


def midi_key(note, ref):
    key = note["pitch"]
    # Even a projection that rounds to an integer can mask a change in Hz.
    if not 0 <= key <= 127:
        raise ValueError(f"Unrepresentable pitch at {ref}: {key}")
    if int(key) != key or frequency(note) != equal_hz(int(key)):
        raise ValueError(f"Unrepresentable pitch at {ref}: {frequency(note)} Hz. Use WAV to preserve tuning")
    return int(key)


def offset_cents(hz, key):
    # Subtract before taking logs so distinct frequencies rounding to the
    # same projected key still have different reported offsets.
    standard = equal_hz(key)
    return 1200 * math.log1p((hz - standard) / standard) / math.log(2)


def pitch_report(event):
    """Describe one sounding anchor. MIDI timing and channel checks are separate."""
    note, origin = event["effective"], event["origin"]
    hz = frequency(note)
    nearest = round(69 + 12 * math.log2(hz / 440))
    key = None
    if note.get("pitchMotion") is not None:
        status = "motion"
    else:
        try:
            key = midi_key(note, event["ref"])
            status = "exact"
        except ValueError:
            status = "fractional-projection" if hz == equal_hz(nearest) else "nonstandard-frequency"
    return dict(origin=origin["pitchSource"] if tuned(origin) else origin["pitch"],
                projection=note["pitch"], baseHz=hz, nearestKey=nearest, nearestName=key_name(nearest),
                offsetCents=offset_cents(hz, nearest),
                midiKey=key, keyStatus=status, silent=event["muted"] or note["velocity"] == 0)
