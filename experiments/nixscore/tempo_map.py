"""Playback clock. Constant segments keep their exact rational periods."""
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
import math


def rational(value):
    if type(value) is int:
        return Fraction(value)
    if (isinstance(value, dict) and set(value) == {"num", "den"}
            and type(value["num"]) is int and type(value["den"]) is int and value["den"] > 0):
        return Fraction(value["num"], value["den"])
    raise ValueError("Expected an exact rational")


def approximate(value):
    """Store numerical integrals as seconds or q to twelve decimal places."""
    return Fraction(round(value * 10**12), 10**12)


@dataclass(frozen=True)
class Ramp:
    axis: str
    span: Fraction
    initial: Fraction
    final: Fraction

    @property
    def slope(self):
        length = self.span if self.axis == "q" else self.duration
        return float((self.final - self.initial) / length)

    @property
    def duration(self):
        if self.axis == "seconds":
            return 120 * self.span / (self.initial + self.final)
        return self.elapsed(self.span)

    def bpm_at(self, x):
        u = x / self.span
        a, b = self.initial, self.final
        if self.axis == "q":
            return a + u*(b-a)
        return math.sqrt((1-u)*a*a + u*b*b)

    def offset_at_bpm(self, bpm):
        """Used to locate extrema of a constant-tempo MIDI approximation."""
        a, b = self.initial, self.final
        if self.axis == "seconds":
            return self.span * (bpm*bpm-a*a) / (b*b-a*a)
        return self.span * (bpm-a) / (b-a)

    def elapsed(self, x):
        # For linear BPM(t), BPM(q)^2 is linear in q. The mean BPM
        # avoids subtracting nearly equal roots when the slope is small.
        a, b = float(self.initial), float(self.final)
        u = float(x / self.span)
        if self.axis == "seconds":
            end = self.bpm_at(x)
            return approximate(120*float(x) / (a+end))
        k = self.slope
        r = k * float(x) / a
        # Avoid rounding a very small final BPM to zero near the end.
        log_ratio = math.log1p(r) if r > -.5 else math.log((1-u) + u*b/a)
        return approximate(60 * log_ratio / k)

    def distance(self, elapsed, expm1=math.expm1):
        """Scalar and NumPy paths share the inverse formula."""
        a, k = float(self.initial), self.slope
        if self.axis == "q":
            return a * expm1(k*elapsed/60) / k
        return elapsed * (a + .5*k*elapsed) / 60


@dataclass(frozen=True, init=False)
class TempoMap:
    positions: tuple
    times: tuple
    periods: tuple
    ramps: tuple

    def __init__(self, speeds):
        positions, times, periods, ramps = [], [Fraction(0)], [], []
        axes = []
        for row in speeds:
            at, bpm = rational(row["at"]), rational(row["bpm"])
            if bpm <= 0 or (at <= positions[-1] if positions else at != 0):
                raise ValueError("Expected positive BPM and increasing positions from zero")
            period = 60 / bpm
            if rational(row["tempo"]) != period * 1000000:
                raise ValueError("Tempo disagrees with BPM")
            if "ramp" in row and row["ramp"] not in ("q", "seconds"):
                raise ValueError("Expected a q or seconds tempo ramp")
            if positions:
                span = at - positions[-1]
                ramp = (Ramp(axes[-1], span, 60/periods[-1], bpm)
                        if axes[-1] and period != periods[-1] else None)
                duration = ramp.duration if ramp else span*periods[-1]
                if duration <= 0:
                    raise ValueError("Tempo ramp shorter than clock resolution")
                times.append(times[-1] + duration)
                ramps.append(ramp)
            axes.append(row.get("ramp"))
            positions.append(at)
            periods.append(period)
        if not positions:
            raise ValueError("Empty tempo map")
        if axes[-1]:
            raise ValueError("Missing tempo ramp endpoint")
        object.__setattr__(self, "ramps", tuple(ramps + [None]))
        object.__setattr__(self, "positions", tuple(positions))
        object.__setattr__(self, "times", tuple(times))
        object.__setattr__(self, "periods", tuple(periods))

    def bpm_at(self, at):
        i = bisect_right(self.positions, at) - 1
        if i < 0:
            raise ValueError("Negative score position")
        ramp = self.ramps[i]
        if not ramp or at == self.positions[i]:
            return 60 / self.periods[i]
        return ramp.bpm_at(at - self.positions[i])

    def seconds(self, at):
        i = bisect_right(self.positions, at) - 1
        if i < 0:
            raise ValueError("Negative score position")
        x = at - self.positions[i]
        ramp = self.ramps[i]
        return self.times[i] + (ramp.elapsed(x) if ramp else x*self.periods[i])

    def position(self, seconds):
        i = bisect_right(self.times, seconds) - 1
        if i < 0:
            raise ValueError("Negative playback time")
        elapsed = seconds - self.times[i]
        ramp = self.ramps[i]
        return self.positions[i] + (approximate(ramp.distance(float(elapsed))) if ramp
                                    else elapsed/self.periods[i])

    def positions_at_frames(self, frames, rate):
        """Map sorted absolute frame indices to q without a scalar loop over samples."""
        import numpy as np
        seconds = frames.astype(np.float64) / rate
        result = np.empty_like(seconds)
        if not len(frames):
            return result
        if frames[0] < 0:
            raise ValueError("Negative playback frame")
        start = 0
        i = bisect_right(self.times, Fraction(int(frames[0]), rate)) - 1
        while start < len(frames):
            stop = (len(frames) if i+1 == len(self.times)
                    else int(np.searchsorted(seconds, float(self.times[i+1]))))
            dt = seconds[start:stop] - float(self.times[i])
            ramp = self.ramps[i]
            distance = ramp.distance(dt, np.expm1) if ramp else dt/float(self.periods[i])
            result[start:stop] = float(self.positions[i]) + distance
            start, i = stop, i+1
        return result

    def key(self):
        return [(q.numerator, q.denominator, p.numerator, p.denominator)
                + ((ramp.axis,) if ramp else ())
                for q, p, ramp in zip(self.positions, self.periods, self.ramps, strict=True)]


def clock_for(study, *, before=False):
    if before and "beforeTimeline" in study:
        timeline = study["beforeTimeline"]
        return TempoMap(timeline["speeds"]) if timeline else study["beforeBpm"]
    return TempoMap(study["timeline"]["speeds"]) if "timeline" in study else study["bpm"]
