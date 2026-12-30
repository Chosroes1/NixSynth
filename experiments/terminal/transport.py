"""Stereo preview. Only explicit play starts mpv or opens a resident stream."""
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import os
from pathlib import Path
import re
import subprocess
import tempfile
from time import perf_counter

import numpy as np
import soundfile as sf

from pluck import RATE, beats, bounds, frame
from stems import StemCache
from timeline import seconds as score_seconds, position as score_position
from production import INPUT_GAIN, Mixdown


def render_tracks(result, bpm, names):
    mix = StemCache().prepare(result, bpm, names)
    return {name: mix[name] for name in mix.stems}


def audition_window(events, bpm, length):
    """Cover both versions' affected notes, including old releases and moves."""
    events = list(events)
    if not events:
        raise ValueError("No notes to audition")
    context = Fraction(1, 4)
    start = max(0, min(beats(e["effective"]["at"]) for e in events) - context)
    score_end = frame(length, bpm)
    # A muted event can have an arbitrarily long nominal release. Only an
    # audible voice can extend the preview beyond the score.
    ends = []
    for e in events:
        end = bounds(e["effective"], bpm, e.get("playing"))[2]
        ends.append(min(score_end, end) if e["muted"] else end)
    tail = max(ends)
    end = max(tail, min(score_end, frame(score_position(bpm, Fraction(tail, RATE)) + context, bpm)))
    return float(start), (frame(start, bpm), end)


class Transport:
    # mpv otherwise prefixes the *next* status with a newline. Terminate each
    # message ourselves so a complete position can be parsed on its first read.
    status_message = "POS=${time-pos/full}\n"

    def mark(self, event):
        """Optional timing probe. Worker events must not block playback."""

    def __init__(self, bpm, length, silent=False, *, stems=None, backend="mpv", mix=None):
        if backend not in ("mpv", "sdl"):
            raise ValueError("Unknown audio backend")
        self.graph = mix
        self.mixdown = Mixdown(mix) if mix else None
        self.backend = backend
        self.output = self.queued = None
        self.bpm, self.length, self.silent = bpm, float(length), silent
        self.at = 0.
        self.loop = False
        self.job = self.player = self.temp = self.pool = None
        self.cache = None
        self.last_mix = None
        self.stems = stems if stems is not None else StemCache()
        self.report = None
        self.buffer = b""

    @property
    def state(self):
        if self.job:
            return "RENDER"
        return "PLAY" if self.active else ("PAUSE" if self.at else "STOP")

    @property
    def active(self):
        return self.job is not None or self.player is not None or self.queued is not None

    def prepare(self, result, names, active, partner=None, *, window=None):
        """Synchronous offline probes accept the result immediately."""
        take, self.report = self._render(result, names, active, partner, window, self.bpm, self.graph)
        return take

    def _render(self, result, names, active, partner, window, clock, graph):
        # The single worker can warm the cache even after cancellation.
        # Only the caller knows whether this request still owns the UI.
        start = perf_counter()
        self.mark("worker")
        tracks = self.stems.prepare(result, clock, names, partner=partner)
        # Repeating a take reuses one final PCM mix, even after a new evaluation.
        key = frozenset(active), window
        reused = self.cache is not None and self.cache[1] == tracks and self.last_mix[0] == key
        # A repaired reload can add or remove a bus graph between A and B.
        if bool(graph) != bool(self.mixdown):
            self.mixdown = Mixdown(graph) if graph else None
            reused = False
        if self.mixdown:
            self.mixdown.graph = graph
            full = self.mixdown.update(result, clock, names, tracks, key[0])
            if self.mixdown.report["peak"] > .65:
                raise ValueError("Project mix exceeds preview headroom. Reduce mix levels.")
            reused = self.mixdown.report["reused"]
            mix = full
            if window:
                # Use the same right edge for both versions, including the bus
                # tail. A shorter version ends in silence, as in A/B export.
                left, right = window
                if not 0 <= left < right <= 60*RATE:
                    raise ValueError("Invalid preview frame range")
                right += self.mixdown.graph.tail
                window = left, right
                mix = np.zeros((right-left,2), np.float32)
                part = full[left:right]
                mix[:len(part)] = part
        else:
            mix = self.last_mix[1] if reused else tracks.mix(key[0], window)
        if self.backend == "sdl":
            take = mix
            self.mark("pcm")
        else:
            take = Path(self.temp.name) / "preview.wav"
            sf.write(take, mix, RATE, subtype="PCM_24")
            self.mark("wav")
        self.cache = result, tracks
        self.last_mix = key, mix
        report = dict(self.stems.report, backend=self.backend, mixReused=reused,
                      mixBytes=mix.nbytes, window=window,
                      readyMs=1000*(perf_counter()-start))
        if self.mixdown:
            report.update(gain=INPUT_GAIN, mix=self.mixdown.report)
        return take, report

    def play(self, study, partner=None, *, window=None):
        self.mark("request")
        self.pause()
        if self.pool is None:
            if self.backend == "mpv":
                self.temp = tempfile.TemporaryDirectory(prefix="nixsynth-")
            self.pool = ThreadPoolExecutor(max_workers=1)
        other = (partner.result, partner.names, partner.bpm) if partner is not None else None
        if window is not None:
            self.at = float(score_position(self.bpm, Fraction(window[0], RATE)))
        self.mark("submit")
        self.job = self.pool.submit(self._render, study.result, study.names, study.audible(),
                                    other, window, self.bpm, self.graph)

    def pause(self):
        if self.job:
            self.job.cancel()
            self.job = None
        if self.queued is not None:
            self.queued = None
            try:
                self.output.clear()
            except ValueError:
                self._close_output()
                raise
        if self.player:
            p, self.player = self.player, None
            p.terminate()
            try:
                p.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            p.stdout.close()

    def stop(self):
        self.pause()
        self.at = 0.

    def _close_output(self):
        self.queued = None
        if self.output is not None:
            self.output.close()
            self.output = None

    def _start_pcm(self, mix):
        from resident import ResidentOutput
        window = self.report["window"]
        # The local mix is already sliced. For a full mix, seek only once.
        origin = window[0] if window else 0
        skip = 0 if window else max(0, min(len(mix)-1, frame(self.at, self.bpm)))
        self.report["opened"] = self.output is None
        if self.output is None:
            self.output = ResidentOutput(self.silent)
        try:
            self.output.start(mix[skip:])
        except ValueError:
            self._close_output()
            raise
        self.queued = origin, len(mix), skip
        self.report.update(driver=self.output.driver, startFrame=origin+skip,
                           submittedFrames=len(mix)-skip)
        self.mark("queued")

    def _end_beat(self):
        """Preserve the resume position while a project effect is ringing."""
        if self.report.get("window"):
            return float(score_position(self.bpm, Fraction(self.report["window"][1], RATE)))
        if "mix" in self.report:
            return float(score_position(self.bpm, Fraction(self.report["mix"]["frames"], RATE)))
        return self.length

    def _poll_pcm(self):
        origin, total, skip = self.queued
        try:
            remaining = self.output.remaining()
        except ValueError:
            self._close_output()
            raise
        if not remaining:
            self.queued = None
            self.at = float(score_position(self.bpm, Fraction(origin, RATE)))
            return "repeat" if self.loop else "end"
        if total-remaining > skip:
            position = float(score_position(self.bpm, Fraction((origin + total - remaining), RATE)))
            self.at = min(position, self._end_beat())
            self.mark("position")

    def poll(self):
        if self.queued is not None:
            return self._poll_pcm()
        if self.job and self.job.done():
            job, self.job = self.job, None
            take, self.report = job.result()
            self.mark("collect")
            if self.backend == "sdl":
                self._start_pcm(take)
                return
            # A local WAV already starts at the requested absolute frame.
            start = 0 if self.report.get("window") else float(score_seconds(self.bpm, self.at))
            command = ["mpv", "--no-config", "--no-input-terminal", "--no-video",
                       "--term-status-msg=" + self.status_message,
                       f"--start={start:.6f}"]
            if self.silent:
                command.append("--ao=null")
            self.player = subprocess.Popen([*command, str(take)], stdin=subprocess.DEVNULL,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.mark("spawn")
            os.set_blocking(self.player.stdout.fileno(), False)
            self.buffer = b""
        if not self.player:
            return
        window = self.report.get("window")
        origin = window[0] / RATE if window else 0.
        data = self.player.stdout.read() or b""
        if data and b"POS=" in self.buffer + data:
            self.mark("positionData")
        *lines, self.buffer = (self.buffer + data).split(b"\n")
        for line in lines:
            match = re.search(rb"POS=(\d+):(\d+):(\d+\.\d+)", line)
            if match:
                h, m, sec = map(float, match.groups())
                seconds = origin + h*3600 + m*60 + sec
                self.at = min(self._end_beat(), float(score_position(self.bpm, seconds)))
                self.mark("position")
        code = self.player.poll()
        if code is not None:
            self.player.stdout.close()
            self.player = None
            self.at = float(score_position(self.bpm, origin))
            if code:
                raise ValueError(f"mpv exited {code} · check audio output")
            return "repeat" if self.loop else "end"

    def close(self):
        self._close_output()
        self.stop()
        if self.pool:
            self.pool.shutdown()
            self.pool = None
        if self.temp:
            self.temp.cleanup()
