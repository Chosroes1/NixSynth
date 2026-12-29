"""Independent, exact playback clock for a resolved Nix timeline."""
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction


def rational(value):
    if type(value) is int:
        return Fraction(value)
    if (isinstance(value, dict) and set(value) == {"num", "den"}
            and type(value["num"]) is int and type(value["den"]) is int and value["den"] > 0):
        return Fraction(value["num"], value["den"])
    raise ValueError("Expected an exact rational")


@dataclass(frozen=True, init=False)
class TempoMap:
    positions: tuple
    times: tuple
    periods: tuple

    def __init__(self, speeds):
        positions, times, periods = [], [], []
        for row in speeds:
            at, bpm = rational(row["at"]), rational(row["bpm"])
            if bpm <= 0 or (at <= positions[-1] if positions else at != 0):
                raise ValueError("Expected positive BPM and increasing positions from zero")
            period = 60 / bpm
            if rational(row["tempo"]) != period * 1000000:
                raise ValueError("Tempo disagrees with BPM")
            times.append(times[-1] + (at-positions[-1])*periods[-1] if times else Fraction(0))
            positions.append(at)
            periods.append(period)
        if not positions:
            raise ValueError("Empty tempo map")
        object.__setattr__(self, "positions", tuple(positions))
        object.__setattr__(self, "times", tuple(times))
        object.__setattr__(self, "periods", tuple(periods))

    def seconds(self, at):
        i = bisect_right(self.positions, at) - 1
        if i < 0:
            raise ValueError("Negative score position")
        return self.times[i] + (at-self.positions[i])*self.periods[i]

    def position(self, seconds):
        i = bisect_right(self.times, seconds) - 1
        if i < 0:
            raise ValueError("Negative playback time")
        return self.positions[i] + (seconds-self.times[i])/self.periods[i]

    def key(self):
        return [(q.numerator, q.denominator, p.numerator, p.denominator)
                for q, p in zip(self.positions, self.periods, strict=True)]


def clock_for(study, *, before=False):
    if before and "beforeTimeline" in study:
        timeline = study["beforeTimeline"]
        return TempoMap(timeline["speeds"]) if timeline else study["beforeBpm"]
    return TempoMap(study["timeline"]["speeds"]) if "timeline" in study else study["bpm"]
