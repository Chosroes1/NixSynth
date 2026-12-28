"""Prepare a local Moon Tour MIDI as an editable excerpt and optional full WAV."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import mido
import numpy as np
import soundfile as sf

from evaluate import ROOT, evaluate
from midi_check import beat, import_score, ticks, verify_clock
from pluck import RATE, Voice, validate
from project import Project
from workbench import write_mix


TEMPLATES = ROOT / "examples/moon-tour"
DEFAULT = ROOT.parents[1] / "assets/midi/月面ツアーへようこそ/月面ツアーへようこそ.mid"
# Zero-based 4/4 bars 29–36, including the sustained tonic in the last bar.
START, LENGTH = 29 * 4, 8 * 4


def prepare(midi):
    # The track-to-instrument map and the clean cut points belong to this arrangement.
    if (midi.type != 1 or midi.ticks_per_beat != 480 or len(midi.tracks) != 12
            or midi.tracks[0].name.lower().replace(" ", "") != "welcometomoontour(kr.palto47)"):
        raise ValueError("Expected KR. Palto47's 12-track, 480 PPQ Moon Tour MIDI")
    data, counts, _ = import_score(midi)
    ppq = midi.ticks_per_beat
    start, stop = START * ppq, (START + LENGTH) * ppq
    parts, tempos = {}, []
    for index, (track, raw) in enumerate(zip(midi.tracks, data["tracks"], strict=True)):
        part = {}
        expression = {}
        for order, message in enumerate(track):
            if message.type == "control_change" and message.control == 11:
                expression[message.channel] = message.value
            key = f"m{order}"
            note = raw["events"].get(key)
            if note is None:
                continue
            at = ticks(note["at"], ppq)
            if message.type == "set_tempo":
                tempos.append((at, index, order, message.tempo))
            if note["kind"] != "note":
                continue
            if not 1 <= index <= 10:
                raise ValueError("Unexpected note outside the ten instrument tracks")
            note["expression"] = expression.get(note["channel"], 127)
            off = at + ticks(note["duration"], ppq)
            if at < start < off or at < stop < off:
                raise ValueError("MIDI revision has a sustained note across the excerpt boundary")
            if start <= at < stop:
                part[key] = dict(note, at=beat(at - start, ppq))
        if part:
            parts[raw["id"]] = part
    if not parts or any(start < tick < stop for tick, *_ in tempos):
        raise ValueError("Expected a nonempty, constant-tempo excerpt")
    tempo = max((row for row in tempos if row[0] <= start), default=(0, 0, 0, 500000))[-1]
    clip = dict(parts=parts, bpm=round(mido.tempo2bpm(tempo)), length=LENGTH)
    return data, clip, counts["paired"]


def full_audio(midi, data, path):
    # Mix complete voices on the source clock, retaining just the overlap with
    # the next block. The editor's fixed-BPM 60-second limit stays unchanged.
    raw = evaluate("examples/moon-tour/full.nix", data)
    verify_clock(midi, raw)
    voices = []
    for e in raw["events"]:
        note = e["value"]
        if note["kind"] != "note":
            continue
        start, off = e["frames"]["on"], e["frames"]["off"]
        validate(note, e["ref"], off - start)
        end = off + round(note["params"]["release"] * RATE)
        voices.append(Voice(start, off, end, note, e["ref"]))
    voices.sort(key=lambda v: v.start)
    frames = max(raw["frames"], max(v.end for v in voices))
    cursor = 0
    tail = np.zeros((0, 2))
    peak = 0.0
    with sf.SoundFile(path, "x", RATE, 2, subtype="PCM_24") as wav:
        for pos in range(0, frames, RATE):
            stop = min(pos + RATE, frames)
            first = cursor
            extent = max(stop, pos + len(tail))
            while cursor < len(voices) and voices[cursor].start < stop:
                extent = max(extent, voices[cursor].end)
                cursor += 1
            block = np.zeros((extent - pos, 2))
            block[:len(tail)] = tail
            for v in voices[first:cursor]:
                block[v.start-pos:v.end-pos] += v.sound()
            out = block[:stop-pos] * 0.5
            if not np.isfinite(out).all() or np.max(abs(out)) >= 1:
                raise ValueError("Invalid or clipping Moon Tour mix")
            peak = max(peak, float(np.max(abs(out))))
            wav.write(out)
            tail = block[stop-pos:]
    with sf.SoundFile(path) as wav:
        if (wav.frames, wav.samplerate, wav.channels, wav.subtype) != (frames, RATE, 2, "PCM_24"):
            raise ValueError("Unexpected WAV format")
        actual = max(float(np.max(abs(b))) for b in wav.blocks(RATE))
        if not 0 < actual < 1 or abs(actual - peak) > 2**-23:
            raise ValueError("Full mix readback failed")
    return dict(path=str(path), frames=frames, peak=actual, notes=len(voices))


def write_score(clip, path):
    """Export a literal reference score, independent of the hand-written arrangement."""
    # IDs are generated by the importer. Never splice MIDI names or text into Nix.
    lines = [
        "# Unofficial Touhou Project fan excerpt. Music by ZUN, MIDI by KR. Palto47.",
        "{ lib }:",
        "let",
        "  note = start: gate: pitch: velocity: expression: channel: onOrder: offOrder: release: offType: {",
        '    kind = "note";',
        "    at = lib.time.fraction start 480;",
        "    duration = lib.time.fraction gate 480;",
        "    inherit pitch velocity expression channel onOrder offOrder release offType;",
        "  };",
        "in {",
        f'  id = "{clip["id"]}";',
        f'  bpm = {clip["bpm"]};',
        f'  length = {clip["length"]};',
    ]
    for track, events in clip["parts"].items():
        lines.append(f"  parts.{track} = {{")
        for key, n in events.items():
            start, gate = ticks(n["at"], 480), ticks(n["duration"], 480)
            lines.append(
                f'    {key} = note {start} {gate} {n["pitch"]} {n["velocity"]} {n["expression"]} '
                f'{n["channel"]} {n["onOrder"]} {n["offOrder"]} {n["release"]} "{n["offType"]}";'
            )
        lines.append("  };")
    path.write_text("\n".join(lines) + "\n}\n", encoding="utf-8")


def build(source, full=False):
    if not source.is_file():
        raise ValueError("Supply your local MIDI path. See docs/manual/moon-tour.md")
    midi = mido.MidiFile(source)
    data, clip, count = prepare(midi)
    clip["id"] = f"moon-tour-{START}-{LENGTH}-" + hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    out = ROOT.parents[1] / "out"
    out.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="moon-tour-", dir=out))
    for name in ("project.nix", "voice.nix"):
        shutil.copyfile(TEMPLATES / name, folder / name)
    write_score(clip, folder / "score.nix")
    project = Project(folder / "project.nix")
    preview = folder / "preview.wav"
    stats = write_mix(project.resolve([]), preview)
    result = dict(directory=str(folder), project=str(project.path), preview=str(preview),
                  sourceNotes=count, tracks=project.tracks, bpm=project.bpm,
                  excerptNotes=len(project.original["events"]), audio=stats)
    if full:
        result["full"] = full_audio(midi, data, folder / "full.wav")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("midi", type=Path, nargs="?", default=DEFAULT)
    parser.add_argument("--full", action="store_true", help="Also render the original tempo map offline")
    parser.add_argument("--studio", action="store_true", help="Open the new excerpt in the terminal")
    args = parser.parse_args()
    try:
        result = build(args.midi, args.full)
        print(json.dumps(result, indent=2), flush=True)
        if args.studio:
            studio = ROOT.parent / "terminal/studio.py"
            sys.exit(subprocess.call([sys.executable, "-B", studio, "--project", result["project"]]))
    except (ValueError, OSError, EOFError) as exc:
        parser.error(str(exc))
