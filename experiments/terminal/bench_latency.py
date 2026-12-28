"""Drive the real terminal loop through a PTY. Only null audio outputs are used."""
import argparse
from contextlib import contextmanager, redirect_stdout
import json
import os
import platform
from statistics import median
import sys
import termios
from threading import Thread
from time import perf_counter
from unittest.mock import patch

from bench_stems import TARGET, estuary
from studio import Study, address, draw
from terminal_io import run
import project


@contextmanager
def terminal():
    master, slave = os.openpty()
    # A full redraw may exceed the PTY buffer. Drain it like a terminal emulator.
    def drain():
        try:
            while os.read(master, 65536):
                pass
        except OSError:
            pass  # Linux returns EIO on the master after the last slave closes.

    with os.fdopen(master, "wb", buffering=0) as keys:
        reader = Thread(target=drain)
        reader.start()
        try:
            with os.fdopen(slave, "w", encoding="utf-8") as screen, redirect_stdout(screen):
                termios.tcsetwinsize(slave, (30, 112))
                yield keys, slave
        finally:
            reader.join()


def sequence(rounds):
    yield "cold", b" "
    for _ in range(rounds):
        yield None, b"0:seek 49\ri"
        yield "edit", b"\x1b[A"
        yield None, b"\r"
        yield "changed", b" "
        yield None, b"0:seek 49\r"
        yield "repeat", b" "
    yield None, b"0:nix apply (n: { velocity = 0.35; })\r"
    yield "preview", b"\x07"
    yield "pair", b"a"
    for _ in range(rounds):
        yield "switchB", b"b"
        yield "switchA", b"a"
    yield None, b"\r:q!\r"


def durations(times):
    ready = "pcm" if "pcm" in times else "wav"
    pairs = {
        "input": ("sent", "key"), "resolve": ("resolveStart", "resolveEnd"),
        "applyNix": ("applyStart", "applyEnd"), "feedback": ("key", "frame"),
        "drawAndFlush": ("draw", "frame"),
        "dispatch": ("request", "submit"), "queue": ("submit", "worker"),
        "prepare": ("worker", ready), "pickup": (ready, "collect"),
        "submitPcm": ("collect", "queued"), "observeDrain": ("queued", "position"),
        "spawn": ("collect", "spawn"), "statusWait": ("spawn", "positionData"),
        "parseWait": ("positionData", "position"), "toPosition": ("request", "position"),
        "toAdvance": ("request", "advanced"), "toScreen": ("request", "progressFrame"),
    }
    return {name: round((times[b]-times[a])*1000, 3)
            for name, (a, b) in pairs.items() if a in times and b in times}


class Probe:
    """One command at a time. Advance only after its frame has been flushed."""
    def __init__(self, study, keys, rounds):
        self.study = study
        self.keys = keys
        self.steps = sequence(rounds)
        self.rows = []
        self.times = None
        self.case = None
        self.player = study.player
        self.player.mark = self.mark

    def mark(self, event):
        if self.times is not None:
            self.times.setdefault(event, perf_counter())

    def timed(self, fn, start, end=None):
        def call(*args, **kwargs):
            self.mark(start)
            result = fn(*args, **kwargs)
            if end:
                self.mark(end)
            return result
        return call

    def finish(self, error=None):
        t = self.times
        row = dict(id=len(self.rows)+1, case=self.case, error=error, iterations=self.iterations,
                   ms=durations(t),
                   timelineMs={k: round((v-t["sent"])*1000, 3) for k, v in t.items()})
        s = self.study
        version = s.panel.listening or "current"
        shown = s.panel.candidate if version == "B" else s
        row.update(version=version, velocity=shown.note["velocity"])
        if "request" in t:
            row.update(startBeat=self.start, observedBeat=self.player.at)
            if "collect" in t:
                report = self.player.report
                if "driver" in report:
                    row["output"] = {k: report[k] for k in
                                     ("driver", "opened", "startFrame", "submittedFrames")}
                if "mix" in report:
                    row["mix"] = report["mix"]
                tracks = report["current"]["tracks"]
                row["cache"] = dict(mixReused=report["mixReused"], gain=report["gain"],
                                    window=report["window"], mixBytes=report["mixBytes"],
                                    reusedTracks=sum(v["action"] == "reused" for v in tracks.values()),
                                    voices=sum(v["synthesized"] for v in tracks.values()))
        self.rows.append(row)

    def before_wait(self):
        s, p = self.study, self.player
        if self.times:
            self.iterations += 1
            if perf_counter()-self.times["sent"] > 20:
                raise TimeoutError(f"No response during {self.case}")
            if "key" not in self.times:
                return
            self.mark("frame")
            if s.message:
                raise RuntimeError(s.message)
            if self.case == "preview" and s.panel.mode != "PREVIEW":
                raise RuntimeError(str(s.panel.output))
            if self.case == "edit" and "resolveEnd" not in self.times:
                raise RuntimeError("Velocity edit did not resolve")
            if self.case not in (None, "edit", "preview"):
                if not p.active:
                    raise RuntimeError("Playback stopped before position advanced")
                if "position" not in self.times or p.at <= self.start:
                    return
                self.mark("progressFrame")
                expected = s.panel.candidate if self.case == "switchB" else s
                if p.cache[0] is not expected.result:
                    raise RuntimeError("Wrong score version played")
            if self.case:
                self.finish()
        self.case, data = next(self.steps)
        self.iterations = 0
        self.start = s.panel.start if s.panel.mode == "PREVIEW" else p.at
        self.times = {"sent": perf_counter()}
        if self.keys.write(data) != len(data):
            raise OSError("Incomplete PTY input")


def measure(rounds, legacy, whole_preview=False, poll_only=False, backend="mpv", production=False):
    if legacy and backend != "mpv":
        raise ValueError("--legacy-status only applies to mpv")
    s = Study(project=estuary(production), silent=True, backend=backend)
    s.index = next(i for i,e in enumerate(s.events) if address(e["ref"]) == TARGET)
    s.param = 2
    s.adjust(1, pick=.45)
    s.seek(49)
    if legacy:
        s.player.status_message = s.player.status_message.rstrip("\n")
    if whole_preview:
        # Reproduce the former full WAV + seek with the same A/B inputs.
        play = s.player.play

        def full_take(study, partner=None, *, window=None):
            if window is not None:
                s.player.at = s.panel.start
            play(study, partner)

        s.player.play = full_take
    report = dict(project=s.project.id, target=TARGET, rounds=rounds, python=platform.python_version(),
                  backend=backend, output="null", legacyStatus=legacy, wholePreview=whole_preview,
                  pollOnly=poll_only, error=None)
    with terminal() as (keys, fd):
        probe = Probe(s, keys, rounds)
        # Instrument this run only. applyNix includes JSON exchange and process startup.
        s.action = probe.timed(s.action, "key")
        s.project.resolve = probe.timed(s.project.resolve, "resolveStart", "resolveEnd")

        def frame(study, width, height):
            probe.mark("draw")
            if probe.times and "position" in probe.times and study.player.at > probe.start:
                probe.mark("advanced")
            return draw(study, width, height)

        try:
            with patch.object(project, "evaluate", probe.timed(project.evaluate, "applyStart", "applyEnd")):
                run(s, frame, fd=fd, before_wait=probe.before_wait, poll_only=poll_only)
        except Exception as exc:
            report["error"] = f"{type(exc).__name__}: {exc}"
            if probe.times:
                probe.finish(report["error"])
        finally:
            s.player.close()
    report["trials"] = probe.rows
    groups = {}
    for row in probe.rows:
        if not row["error"]:
            for name, value in row["ms"].items():
                groups.setdefault(row["case"], {}).setdefault(name, []).append(value)
    report["medianMs"] = {case: {k: median(v) for k,v in fields.items()}
                          for case,fields in groups.items()}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("mpv", "sdl"), default="mpv")
    parser.add_argument("--production", action="store_true", help="Play the project with buses")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--legacy-status", action="store_true", help="Wait for the next mpv status line")
    parser.add_argument("--whole-preview", action="store_true", help="Compare A/B with full WAV + seek")
    parser.add_argument("--poll-only", action="store_true", help="Use the old 50 ms playback polling loop")
    args = parser.parse_args()
    if not 1 <= args.rounds <= 30:
        parser.error("Expected 1..30 rounds")
    try:
        result = measure(args.rounds, args.legacy_status, args.whole_preview, args.poll_only, args.backend, args.production)
    except (OSError, ValueError, RuntimeError) as exc:
        result = dict(error=f"{type(exc).__name__}: {exc}", trials=[], medianMs={})
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(1 if result["error"] else 0)
