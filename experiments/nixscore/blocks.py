"""On-demand voices, block mixing and stateful stereo routing."""
from copy import deepcopy
import math

import numpy as np

from mixgraph import Delay, merge
from pluck import RATE
from stems import changed_window, group_voices, signature


MAX_LIVE_BYTES = 64 << 20
VOICE_FRAME_BYTES = 2 * np.dtype(np.float64).itemsize


class Echo:
    """One delayed copy of the entire dry bus. History contains dry samples only."""
    def __init__(self, delay):
        self.tap = Delay(delay) if delay else None

    def process(self, dry):
        if self.tap is None:
            return dry
        return dry + np.float32(.25) * self.tap.process(dry)


class BlockRenderer:
    """Playback uses a fixed gain. Never normalize an individual block."""
    def __init__(self, result, bpm, names, *, gain, active=None, delay=0, mix=None,
                 checkpoints=False, cached=None, streaming=False):
        if type(delay) is not int or not 0 <= delay <= RATE * 4:
            raise ValueError("Expected 0 to 4 seconds of delay in whole frames")
        if not math.isfinite(gain) or not 0 < gain <= 1:
            raise ValueError("Expected gain in (0, 1]")
        self.streaming = streaming
        # Direct WAV export sums in score order at float64 precision (pluck.render).
        # Project buses and the player retain their float32 track arithmetic.
        self.dtype = np.float64 if streaming and mix is None else np.float32
        groups, self.dry_frames = group_voices(result, bpm, names, streaming=streaming)
        if mix is not None and (delay or not mix.tracks <= groups.keys()):
            raise ValueError("Mix requires matching tracks and no additional master echo")
        if cached is not None and (not mix or cached.frames != self.dry_frames):
            raise ValueError("Cached tracks require a matching mix and length")
        if mix and mix.lanes and mix.bpm != bpm:
            raise ValueError("Automation tempo does not match score")
        self.snapshots = {}
        self.resume_frame = 0
        self.interval = 0
        if mix and mix.recurrent:
            # Snapshots belong to a frozen score and graph, never to a mutable draft.
            groups, mix = deepcopy((groups, mix))
            if checkpoints:
                # At most one snapshot per second and 16 MiB of history samples.
                size = sum(n.get("frames", 0)*8 for n in mix.nodes.values())
                limit = (16 << 20) // size
                if limit:
                    self.interval = max(RATE, math.ceil((self.dry_frames+mix.tail)/limit))
        self.mix = mix
        self.groups = {k: v for k,v in groups.items() if (active is None or k in active)
                       and (mix is None or k in mix.tracks)}
        self.inputs = {k: tuple(map(signature, voices)) for k, voices in self.groups.items()}
        self.cached = cached
        if cached is not None:
            for name, inputs in self.inputs.items():
                if name not in cached.stems or cached.stems[name].inputs != inputs:
                    raise ValueError(f"Stale cached track {name}")
        self.delay = delay
        self.gain = np.float32(gain)
        self.tail = mix.tail if mix else delay
        self.frames = self.dry_frames + self.tail
        self.rendered = self.max_voice_bytes = 0

    @property
    def snapshot_bytes(self):
        return sum(tap.history.nbytes for bank in self.snapshots.values() for tap in bank.values())

    def blocks(self, size, start=0, stop=None):
        """Emit exactly [start, stop), rebuilding the required delay history."""
        if type(size) is not int or size <= 0:
            raise ValueError("Expected a positive block size")
        if stop is None:
            stop = self.frames
        if type(start) is not int or type(stop) is not int or not 0 <= start <= stop <= self.frames:
            raise ValueError("Invalid frame interval")
        self.rendered = self.max_voice_bytes = 0
        if start == stop:
            return
        echo = Echo(self.delay)
        pos = max(0, start-self.tail)
        if self.mix and self.mix.recurrent:
            pos = max((p for p in self.snapshots if p <= start), default=0)
        self.resume_frame = pos
        if pos in self.snapshots:
            history = deepcopy(self.snapshots[pos])
        else:
            history = self.mix.history() if self.mix else None
        next_save = max(self.snapshots, default=0)+self.interval
        # Start times decide when to synthesize. Original indices decide the
        # float32 summation order even when the input score is not time-sorted.
        pending = {}
        if self.cached is None:
            for name, voices in self.groups.items():
                waiting = ((v.start, i, v) for i, v in enumerate(voices)
                           if v.end > pos and v.start < stop)
                pending[name] = sorted(waiting, reverse=True)
        sounding = {k: {} for k in pending}
        live_bytes = 0
        while pos < stop:
            end = min(pos+size, start if pos < start else stop)
            tracks = {}
            if self.cached is not None:
                for name in self.groups:
                    part = self.cached.stems[name].samples[pos:end]
                    if len(part):
                        track = np.zeros((end-pos, 2), dtype=self.dtype)
                        track[:len(part)] = part * self.gain
                        tracks[name] = track
            if not self.mix:
                dry = np.zeros((end-pos, 2), dtype=self.dtype)
            for name, waiting in pending.items():
                live = sounding[name]
                while waiting and waiting[-1][0] < end:
                    _, index, voice = waiting.pop()
                    if self.streaming and live_bytes + (voice.end-voice.start)*VOICE_FRAME_BYTES > MAX_LIVE_BYTES:
                        raise ValueError(f"Live voice samples exceed {MAX_LIVE_BYTES} bytes at frame {pos}")
                    live[index] = voice, voice.sound()
                    live_bytes += live[index][1].nbytes
                    self.rendered += 1
                self.max_voice_bytes = max(self.max_voice_bytes, live_bytes)
                if not live:
                    continue
                track = np.zeros((end-pos, 2), dtype=self.dtype)
                for i in sorted(live):
                    voice, samples = live[i]
                    a, b = max(pos, voice.start), min(end, voice.end)
                    track[a-pos:b-pos] += samples[a-voice.start:b-voice.start]
                    if voice.end <= end:
                        live_bytes -= samples.nbytes
                        del live[i]
                    del samples
                track *= self.gain
                if self.mix:
                    tracks[name] = track
                else:
                    dry += track
            wet = self.mix.process(tracks, end-pos, history, start=pos) if self.mix else echo.process(dry)
            if self.interval and end >= next_save and end < self.frames:
                self.snapshots[end] = deepcopy(history)
                next_save = end+self.interval
            if pos >= start:
                yield wet
            pos = end

    def affected(self, newer):
        """Conservative frame intervals for patching an existing mix."""
        return self._difference(newer)[0]

    def inherit_prefix(self, previous):
        """Only input before the first changed frame can seed the new history."""
        intervals, boundary = previous._difference(self)
        if self.interval and self.interval == previous.interval:
            self.snapshots = {p: h for p,h in previous.snapshots.items()
                              if p <= boundary and p < self.frames}
        return intervals

    def _difference(self, newer):
        if (self.gain != newer.gain or self.delay != newer.delay
                or bool(self.mix) != bool(newer.mix)
                or (self.mix and (self.mix.bpm != newer.mix.bpm or self.mix.output != newer.mix.output
                                  or self.mix.nodes != newer.mix.nodes))):
            return [(0, newer.frames)], 0
        changes = {}
        for name in self.groups.keys() | newer.groups.keys():
            old = self.inputs.get(name, ())
            new = newer.inputs.get(name, ())
            if old != new:
                changes[name] = changed_window(old, new)
        boundary = min((a for a,b in changes.values()), default=self.frames)
        if self.mix:
            spans = self.mix.affected(changes, newer.frames)
            # More timeline can expose old feedback even after the last dry note.
            if self.mix.recurrent and newer.frames > self.frames:
                spans = merge([*spans, (self.frames, newer.frames)], newer.frames)
            return spans, boundary
        ranges = list(changes.values())
        if self.delay:
            ranges.extend((a+self.delay, b+self.delay) for a, b in changes.values())
        return merge(ranges, newer.frames), boundary
