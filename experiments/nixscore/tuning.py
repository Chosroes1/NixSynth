"""Static pitch at the boundary between evaluated scores, audio and MIDI."""
import math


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
