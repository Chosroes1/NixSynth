"""Opt-in pitch study. Positions run from attack to key-up in physical time."""
from copy import deepcopy
import math

import numpy as np

from tuning import frequency, tuned

TAG = "nixscore-motion-1"
ANCHORS = {"cents", "hz", "degrees"}


def motion(note):
    value = note.get("pitchMotion")
    if value is None:
        return None
    if not isinstance(value, dict) or value.get("_type") != TAG:
        raise ValueError("Expected pitchMotion from lib.tuning.motion")
    return value


def number(x, low, high):
    return type(x) in (int, float) and low <= x <= high


def validate_motion(m):
    if (not isinstance(m, dict) or m.keys() != {"_type", "points", "vibrato"}
            or m["_type"] != TAG or not isinstance(m["points"], list)
            or not 2 <= len(m["points"]) <= 128):
        raise ValueError("Expected 2–128 pitch points")
    previous = -1
    for point in m["points"]:
        if (not isinstance(point, list) or len(point) != 2 or not number(point[0], 0, 1)
                or point[0] <= previous or not number(point[1], -12700, 12700)):
            raise ValueError("Use increasing gate fractions and finite cents")
        previous = point[0]
    if m["points"][0][0] != 0 or previous != 1:
        raise ValueError("Pitch curve must span 0 to 1")
    vib = m["vibrato"]
    if (not isinstance(vib, list) or len(vib) != 2 or not number(vib[0], 0, 30)
            or not number(vib[1], 0, 1200) or bool(vib[0]) != bool(vib[1])):
        raise ValueError("Expected vibrato Hz,depth up to 30,1200 or 0,0")


def validate_edit(change):
    if (not isinstance(change, dict) or not change or change.keys() - ANCHORS - {"motion"}
            or len(change.keys() & ANCHORS) > 1
            or not number(change.get("hz", 440), 8, 13000)
            or not number(change.get("cents", 0), -12700, 12700)
            or type(change.get("degrees", 0)) is not int or abs(change.get("degrees", 0)) > 10**9):
        raise ValueError("Expected one pitch anchor and/or motion")
    if change.get("motion") is not None:
        validate_motion(change["motion"])


def extent(m):
    if not m:
        return 0, 0
    depth = m["vibrato"][1]
    offsets = [c for _, c in m["points"]]
    return min(offsets) - depth, max(offsets) + depth


def validate_range(note, ref):
    m = motion(note)
    if m:
        validate_motion(m)
        low, high = extent(m)
        key = note["pitch"] * 100
        if key + low < -1e-8 or key + high > 12700 + 1e-8:
            raise ValueError(f"Pitch motion exceeds keys 0–127 at {ref}")


def offsets(m, elapsed, duration):
    """Cents at an array of elapsed seconds. Hold the final offset in release."""
    x, y = zip(*m["points"])
    rate, depth = m["vibrato"]
    t = np.clip(elapsed, 0, duration)
    return np.interp(t / duration, x, y) + depth * np.sin(2*np.pi*rate*t)


def oscillator(note, gate, size, rate):
    """Integrate instantaneous frequency. Sample zero has phase zero."""
    m = motion(note)
    # A flat zero curve should use the instrument's original phase calculation.
    if not m or (m["vibrato"][1] == 0 and all(c == 0 for _, c in m["points"])):
        return None, frequency(note)
    cents = offsets(m, np.arange(size) / rate, gate / rate)
    hz = frequency(note) * np.exp2(cents / 1200)
    cycles = np.empty(size)
    cycles[0] = 0
    np.cumsum(hz[:-1] / rate, out=cycles[1:])
    return cycles, float(hz.max())


def amend_pitch(event, tokens, edit=None):
    """CLI and terminal share one syntax. Each assignment replaces its field."""
    edit = deepcopy(edit if edit is not None else event["edit"] or {"ref": event["ref"]})
    change = edit.setdefault("pitchEdit", {})
    seen = set()
    if not tokens:
        raise ValueError("Use cents=25, hz=432, degrees=1, glide=50, bend=0:0,1:25 or vib=5,12")
    for token in tokens:
        key, _, value = token.partition("=")
        field = ("anchor" if key in ANCHORS else "points" if key in ("glide", "bend") else key)
        if field in seen or (field in ("points", "vib") and "motion" in seen
                             or field == "motion" and seen & {"points", "vib"}):
            raise ValueError("Conflicting pitch assignments")
        seen.add(field)
        if field == "anchor":
            for name in ANCHORS:
                change.pop(name, None)
            edit.pop("transpose", None)
            if "pitch" in edit.get("set", {}):
                del edit["set"]["pitch"]
                if not edit["set"]:
                    del edit["set"]
            if key in ANCHORS:
                change[key] = int(value) if key == "degrees" else float(value)
            elif value != "inherit":
                raise ValueError("Use anchor=inherit")
        elif key == "motion" and value in ("off", "inherit"):
            if value == "off":
                change["motion"] = None
            else:
                change.pop("motion", None)
        elif key in ("glide", "bend", "vib"):
            m = change.setdefault("motion", deepcopy(motion(event["effective"])))
            if not m:
                m = change["motion"] = dict(_type=TAG, points=[[0, 0], [1, 0]], vibrato=[0, 0])
            if key == "glide":
                m["points"] = [[0, 0], [1, float(value)]]
            elif key == "bend":
                m["points"] = [list(map(float, p.split(":"))) for p in value.split(",")]
            else:
                m["vibrato"] = list(map(float, value.split(",")))
        else:
            raise ValueError(f"Unknown pitch assignment: {token}")
    if change:
        validate_edit(change)
    else:
        del edit["pitchEdit"]
    return edit


def onset_key(note):
    m = motion(note)
    return note["pitch"] + m["points"][0][1]/100 if m else note["pitch"]


def fine_pitch(event):
    return (tuned(event["inherited"]) or type(event["effective"]["pitch"]) is float
            or "pitchEdit" in (event["edit"] or {}))


def nudge(event, edit, semitones):
    change = edit.get("pitchEdit", {})
    if "degrees" in change:
        raise ValueError("Use degrees=N or anchor=inherit before moving by cents")
    if "hz" in change or "pitch" in edit.get("set", {}):
        token = f'hz={frequency(event["effective"]) * 2**(semitones/12)}'
    else:
        delta = change.get("cents", edit.get("transpose", 0)*100) + semitones*100
        token = f"cents={delta}" if delta else "anchor=inherit"
    return amend_pitch(event, [token], edit)


def toggle_anchor(event):
    edit = event["edit"] or {}
    hz = frequency(event["effective"])
    if "hz" in edit.get("pitchEdit", {}) or "pitch" in edit.get("set", {}):
        cents = 1200 * math.log2(hz / frequency(event["inherited"]))
        token = f"cents={cents}" if cents else "anchor=inherit"
    else:
        token = f"hz={hz}"
    return amend_pitch(event, [token])
