"""Optional touch study. Resolve neighbors in beats before rounding endpoints."""
from collections import defaultdict
from fractions import Fraction
from itertools import groupby

import numpy as np

from tempo_map import rational


def exact(q):
    return dict(num=q.numerator, den=q.denominator)


def validate_touch(touch):
    if (not isinstance(touch, dict) or touch.keys() != {"_type", "hold", "gain", "legato"}
            or touch["_type"] != "nixscore-touch-1" or rational(touch["hold"]) <= 0):
        raise ValueError("Expected lib.touch with positive hold")
    lane = touch["legato"]
    if lane is not None and not (isinstance(lane, str) and lane):
        raise ValueError("Expected a named legato voice")
    validate_gain(touch["gain"])


def amend_gain(edit, text):
    """Replace one curve, leaving the inherited hold and voice name live."""
    if text == "inherit":
        return {key: value for key, value in edit.items() if key != "gainCurve"}
    points = None if text == "off" else [list(map(float, p.split(":"))) for p in text.split(",")]
    validate_gain(points)
    return dict(edit, gainCurve=points)


def validate_gain(points):
    if points is None:
        return
    if not isinstance(points, list) or not 2 <= len(points) <= 128:
        raise ValueError("Expected 2–128 gain points")
    previous = -1
    for point in points:
        if (not isinstance(point, list) or len(point) != 2
                or not all(type(x) in (int, float) and 0 <= x <= 1 for x in point)
                or point[0] <= previous):
            raise ValueError("Expected increasing positions and gain in [0,1]")
        previous = point[0]
    if points[0][0] != 0 or previous != 1:
        raise ValueError("Gain curve must span 0 to 1")


def pedal_up(pedal, off):
    if (not isinstance(pedal, dict) or pedal.keys() != {"_type", "spans"}
            or pedal["_type"] != "nixscore-pedal-1" or not isinstance(pedal["spans"], list)
            or not pedal["spans"]):
        raise ValueError("Expected sustainPedal intervals")
    previous = caught = None
    for span in pedal["spans"]:
        if not isinstance(span, list) or len(span) != 2:
            raise ValueError("Expected a pedal down/up pair")
        down, up = map(rational, span)
        if not 0 <= down < up or previous is not None and previous >= down:
            raise ValueError("Expected disjoint pedal intervals with a gap")
        if down <= off < up:
            caught = up
        previous = up
    return caught


def phrasing(events):
    """Indexed like events. Equal onsets break the lane on both sides."""
    rows = [None] * len(events)
    lanes = defaultdict(list)
    for i, event in enumerate(events):
        note = event["effective"]
        if "touch" not in note and "sustainPedal" not in note:
            continue
        if "touch" in note:
            validate_touch(note["touch"])
        touch = note.get("touch", {})
        start = rational(note["at"])
        duration = rational(note["duration"])
        off = start + duration * rational(touch.get("hold", 1))
        rows[i] = dict(scoreOff=exact(start+duration), keyOff=exact(off))
        lane = touch.get("legato")
        silent = touch.get("gain") and not any(y for _, y in touch["gain"])
        if lane and not event["muted"] and not silent and note["velocity"] > 0:
            lanes[note["track"], lane].append((start, i, off))

    for lane in lanes.values():
        previous = None
        for start, group in groupby(sorted(lane), key=lambda item: item[0]):
            chord = list(group)
            if len(chord) != 1:
                previous = None
                continue
            _, i, off = chord[0]
            if previous is not None:
                j, last = previous
                if start <= last:
                    # Preserve intentional longer holds. Do not bridge rests.
                    overlap = min(Fraction(1, 12), (off-start)/2)
                    rows[j]["keyOff"] = exact(max(last, start+overlap))
                    rows[j]["legatoTo"] = events[i]["ref"]
                    rows[i]["legatoFrom"] = events[j]["ref"]
            previous = i, off

    for row, event in zip(rows, events):
        if row is not None:
            note = event["effective"]
            off = rational(row["keyOff"])
            up = pedal_up(note["sustainPedal"], off) if "sustainPedal" in note else None
            row["pedalUp"] = exact(up) if up is not None else None
            row["releaseAt"] = row["pedalUp"] or row["keyOff"]
    return rows


def shape(samples, points, key_frames, joined, rate):
    """Scale post-normalization stereo. Both curves freeze at key-up."""
    if points:
        x, y = zip(*points)
        samples *= np.interp(np.arange(len(samples))/key_frames, x, y)[:, None]
    if joined:
        # A smooth entry under the preceding key masks the new transient.
        length = min(key_frames, round(.035*rate))
        samples[:length] *= np.sin(np.arange(length) * (np.pi/2 / length))[:, None]**2
    return samples
