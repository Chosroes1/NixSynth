"""An experimental terminal editor for the Lanterns study."""
import argparse
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import unicodedata

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nixscore"))
from lab import address, beat, display
from pluck import RATE, bounds, voice_for
from model import Study, family
from pitch_motion import fine_pitch, motion, offsets, onset_key
from tuning import frequency
from timeline import bar_start, group_start, locate, seconds
from tempo_map import rational
from panel import path_values
from rules import editable_velocity, manual_first


# Only foreground colors, so kitty keeps its own background and opacity.
INK, FAINT, GRID = "d8e6f3", "92a6bd", "475f79"
MINT, SKY, IRIS, GOLD = "68f5c1", "6ac5ff", "c2a1ff", "ffbc67"
TABS = ("Roll", "Steps", "Trace", "Tracks")


def pitch(n):
    key = int(np.floor(n + .5))
    name = "C C# D D# E F F# G G# A A# B".split()[key % 12] + str(key // 12 - 1)
    cents = round((n-key)*100, 2)
    return name + (f"{cents:+g}¢" if cents else "")


def grid_label(key):
    cents = round(key * 100) % 100
    return f"+{cents:02}" if cents else pitch(round(key))


def contour(note, bpm, positions, playing=None):
    start, off, _ = bounds(note, bpm, playing)
    elapsed = np.array([float(seconds(bpm, Fraction(str(q)))) for q in positions]) - start/RATE
    return note["pitch"] + offsets(motion(note), elapsed, (off-start)/RATE) / 100


def width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


class Screen:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.rows = [[(" ", None)] * w for _ in range(h)]
        self.hits = {}

    def put(self, x, y, text, color=INK, hit=None):
        for c in text:
            if not c.isprintable() or unicodedata.combining(c):
                c = "?"
            size = width(c)
            if x < 0 or x + size > self.w or not 0 <= y < self.h:
                break
            self.rows[y][x] = c, color
            if size == 2:
                self.rows[y][x+1] = "", color
            if hit:
                self.hits[x, y] = hit
            x += size

    def box(self, x, y, w, h, label, color):
        self.put(x, y, "╭" + "─" * (w-2) + "╮", GRID)
        self.put(x+2, y, f" {label} ", color)
        for row in range(y+1, y+h-1):
            self.put(x, row, "│", GRID)
            self.put(x+w-1, row, "│", GRID)
        self.put(x, y+h-1, "╰" + "─" * (w-2) + "╯", GRID)

    def lines(self, ansi=True):
        for row in self.rows:
            line, previous = [], None
            for c, color in row:
                if ansi and color and color != previous:
                    r, g, b = bytes.fromhex(color)
                    line.append(f"\033[38;2;{r};{g};{b}m")
                    previous = color
                line.append(c)
            yield "".join(line) + ("\033[0m" if ansi else "")


def tint(study, i):
    e = study.events[i]
    if i == study.index:
        return GOLD
    if family(e) == family(study.current):
        return MINT
    palette = (SKY, IRIS, "f9a4ce", "7ed8e0", "a3cb8c", "f5a292")
    return palette[study.tracks.index(study.names[i]) % len(palette)]


def parameters(event):
    edit = event["edit"] or {}
    absolute = "pitch" in edit.get("set", {}) or "hz" in edit.get("pitchEdit", {})
    engine = event["effective"].get("engine")
    color = {"hat": "Click", "kick": "Click", "snare": "Click", "table": "Smooth", "graph": "Wet"}
    velocity = "Vel in" if manual_first(event.get("transform", {})) else "Velocity"
    return ("Pitch =" if absolute else "Pitch Δ", color.get(engine, "Pick"), velocity)


def inspector(s, c, x, w):
    c.box(x, 2, w, 12, "Local edit", GOLD)
    e = s.current
    n, base = e["effective"], e["inherited"]
    c.put(x+2, 3, address(e["ref"])[:w-4], INK)
    label = f"@{beat(n['at'])}   gate {beat(n['duration'])}   {pitch(n['pitch'])}"
    c.put(x+2, 4, label[:w-4], FAINT)
    fixed = "duration" in (e["edit"] or {}).get("set", {})
    report = e.get("gestureReport")
    label = f"{len(report['steps'])} steps" if report else "fixed" if fixed else "inherited"
    if "playing" in e:
        play = e["playing"]
        label = f"key↑ {beat(play['keyOff'])}  rel {beat(play['releaseAt'])}"
        if "legatoFrom" in play:
            label += " legato"
    else:
        label = f"off {beat(n['at']) + beat(n['duration'])}   {label}"
    c.put(x+2, 5, label[:w-4], SKY)
    c.put(x+2, 6, "           Base    Now", FAINT)
    for j, name in enumerate(parameters(e)):
        def get(note):
            return (pitch(note["pitch"]), f"{note['params']['pick']:.3f}", f"{note['velocity']:.2f}")[j]
        left, right = get(base), get(n)
        if j == 2 and manual_first(e.get("transform", {})):
            right = f"{editable_velocity(e):.2f}"
            c.put(x+2, 10, f"  Vel out  {n['velocity']:.4g}", MINT)
        label = "› " if j == s.param else "  "
        row = f"{label}{name:8} {left:5} → {right:5}" + (" *" if left != right else "")
        if j == 0 and (fine_pitch(e) or motion(n)):
            row = f"{label}{name:8} {frequency(n):.6f} Hz"
        c.put(x+2, 7+j, row[:w-4], GOLD if s.param == j else INK, ("param", j))
    bar = w-6
    c.put(x+2, 11, "├" + "─"*bar + "┤", FAINT)
    for i in range(bar):
        c.hits[x+3+i, 11] = ("pick", i/(bar-1))
    c.put(x+3+round((bar-1)*base["params"]["pick"]), 11, "○", SKY)
    c.put(x+3+round((bar-1)*n["params"]["pick"]), 11, "◆", GOLD)
    gain = n.get("touch", {}).get("gain")
    if gain:
        times, levels = zip(*gain)
        values = np.interp(np.linspace(0, 1, w-10), times, levels)
        c.put(x+2, 12, "Gain " + "".join("▁▂▃▄▅▆▇█"[round(v*7)] for v in values), MINT)
    elif motion(n):
        rate, depth = motion(n)["vibrato"]
        label = f'{len(motion(n)["points"])} pts · vib {rate:g}Hz ±{depth:g}¢'
        c.put(x+2, 12, label[:w-4], SKY)
    else:
        c.put(x+2, 12, "0    i to edit    " + " "*(w-23) + "1", FAINT)


def scope(s, c, x, w, last):
    # First 12 ms of the selected voice. Overlay on one common amplitude scale.
    c.box(x, 14, w, last-13, "Attack · 12 ms", SKY)
    e = s.current
    samples = round(.012 * RATE)
    def attack(event):
        voice = voice_for(event, s.bpm, event.get("playing"))
        if voice.end - voice.start > 60*RATE:
            return np.zeros(samples)
        # Keep the time axis fixed even if the voice ends before 12 ms.
        signal = voice.sound()[:samples, 0]
        return np.pad(signal, (0, samples-len(signal))) if len(signal) < samples else signal
    if getattr(s, "_scope_event", None) is not e:
        base = dict(e, effective=e["inherited"])
        if "playing" in e:
            base = next(row for row in s.project.original["events"] if row["ref"] == e["ref"])
        s._attacks = attack(base), attack(e)
        s._scope_event = e
    a, b = s._attacks
    c.put(x+2, 15, "┄ base", SKY)
    c.put(x+12, 15, "━ now", GOLD)
    columns, rows = w-4, last-16
    scale = (4*rows-1) / 2
    peak = max(abs(a).max(), abs(b).max(), 1e-9)
    dots = ((1, 2, 4, 64), (8, 16, 32, 128))
    pixels = {}
    for signal, color in ((a, SKY), (b, GOLD)):
        previous = None
        for col, value in enumerate(np.interp(np.linspace(0, samples-1, columns*2), np.arange(samples), signal)):
            y = round((1-value/peak)*scale)
            if previous is None:
                previous = y
            for yy in range(min(y, previous), max(y, previous)+1):
                cell = col//2, yy//4
                bits = pixels.get(cell, (0, None))[0]
                pixels[cell] = bits | dots[col%2][yy%4], color
            previous = y
    for (i, j), (bits, color) in pixels.items():
        c.put(x+2+i, 16+j, chr(0x2800+bits), color)



def roll(s, c, w, last):
    table = s.project.timeline if s.project else None
    top = 6 if table else 5
    velocity = 4 if last >= 20 else 0
    bottom = last-1-velocity
    cols = w-9
    middle = (top + bottom)//2
    c.grid = (7, top, cols, bottom)

    def pos(at):
        return 7 + int(np.floor((float(at)-s.start) * cols / s.span))

    for j, name in enumerate(window(s.tracks, s.name, (w-3)//10)):
        color = tint(s, s.names.index(name)) if name in s.audible() else GRID
        marker = "›" if name == s.name else " "
        flag = "M" if name in s.muted else "S" if name in s.solo else " "
        c.put(2 + j*10, 3, f"{marker}{name[:6]:6} {flag}", GOLD if name == s.name else color, ("track", name))
    for y in range(top, bottom+1):
        key = s.center + (middle-y)*s.scale
        if 0 <= key <= 127:
            selected = abs(key - onset_key(s.note)) <= s.scale / 2
            c.put(2, y, f"{grid_label(key):>4}", GOLD if selected else FAINT)
    for x in range(cols):
        c.hits[7+x, 4] = ("seek", s.start+x*s.span/cols)
    if table:
        rows = table["signatures"]
        # Sample visible cells only. Very fine meters must not expand the whole score.
        previous_group = None
        c.put(2, 4, "BAR", FAINT)
        c.put(2, 5, "BPM", GOLD)
        by_bar = {r["bar"]:r for r in rows}
        edge = 7
        for col in range(cols):
            q = Fraction(str(s.start + (col+1)*s.span/cols))
            row, bar, group = locate(rows, q)
            if previous_group == (bar, group):
                continue
            previous_group = bar, group
            at = max(0, group_start(rows, row, bar, group))
            downbeat = at == bar_start(rows, bar)
            x = pos(at)
            if not 7 <= x < w-2:
                continue
            for y in range(top, bottom+1):
                c.put(x, y, "│" if downbeat else "·", GRID)
            if downbeat and (x >= edge or bar in by_bar):
                hit = ("marker", by_bar[bar]) if bar in by_bar else None
                label = f"{bar}·{row['numerator']}/{row['denominator']}"
                c.put(x+1, 4, label[:w-3-x], SKY if hit else FAINT, hit)
                edge = x+len(label)+2
        speeds = [(pos(rational(r["at"])), r) for r in table["speeds"]]
        for i, (x, row) in enumerate(speeds):
            if 7 <= x < w-2:
                end = min(w-2, speeds[i+1][0] if i+1 < len(speeds) else w-2)
                label = f"♩{rational(row['bpm'])} {row['id']}"
                if "ramp" in row:
                    label += " →q" if row["ramp"] == "q" else " →s"
                c.put(x, 5, label[:max(0, end-x)], GOLD, ("marker", row))
    else:
        for b in range(int(s.start), int(s.start+s.span)+1):
            x = pos(b)
            if x < 7 or x >= w-2:
                continue
            if b % 4 == 0 or cols/s.span >= 5:
                c.put(x, 4, str(b)[:w-1-x], FAINT)
            if cols >= s.span or b % 4 == 0:
                for y in range(top, bottom+1):
                    c.put(x, y, "│" if b % 4 == 0 else "·", GRID)
    if velocity:
        c.put(2, bottom+1, "─"*(w-4), GRID)
        c.put(2, bottom+3, "VEL", FAINT)
    cursor = pos(s.player.at)
    if 7 <= cursor < w-2:
        c.put(cursor, 4, "▼", MINT)
        for y in range(top, bottom+1):
            c.put(cursor, y, "┊", MINT)
    # Paint the active track and then the selection last when cells coincide.
    for i in sorted(range(len(s.events)), key=lambda i: (i == s.index, s.names[i] == s.name)):
        e = s.events[i]
        n = e["effective"]
        start = beat(n["at"])
        x = pos(start)
        end = max(x+1, pos(start + beat(n["duration"])))
        if end <= 7 or x >= w-2:
            continue
        color = tint(s, i) if s.names[i] in s.audible() or i == s.index else GRID
        left, right = max(7, x), min(w-2, end)
        symbol = "◇" if e["edit"] else "▰"
        if family(e) == family(s.current):
            symbol = "◆" if i == s.index else "●"
        if s.marks and address(e["ref"]) in s.marks:
            symbol = "◈"
        head = "╴" if x < 7 else symbol
        if motion(n):
            positions = s.start + (np.arange(left, right)-7)*s.span/cols
            keys = contour(n, s.bpm, positions, e.get("playing"))
            rows = middle - np.floor((keys - s.center)/s.scale + .5).astype(int)
            for col, y in enumerate(rows, left):
                if top <= y <= bottom:
                    c.put(col, y, head if col == left else "━", color, ("event", i))
        else:
            y = middle - int(np.floor((n["pitch"] - s.center)/s.scale + .5))
            if top <= y <= bottom:
                c.put(left, y, head + "━"*(right-left-1), color, ("event", i))
        if velocity and x >= 7 and s.names[i] == s.name:
            for j in range(3):
                level = min(8, max(0, round(n["velocity"] * 24)-j*8))
                if level:
                    c.put(x, last-1-j, " ▁▂▃▄▅▆▇█"[level], color, ("event", i))


def window(items, selected, count):
    start = max(0, min(items.index(selected) - count//2, len(items)-count))
    return items[start:start+count]


def steps(s, c, w, last):
    c.put(2, 3, "   Beat   Key  Gate   Vel   Pick   Track / ID", FAINT)
    for y, i in enumerate(window(list(range(len(s.events))), s.index, last-4), 4):
        e = s.events[i]
        n = e["effective"]
        mark = ("›" if i == s.index else " ") + ("*" if e["edit"] else " ")
        name = s.names[i] if w >= 50 else s.names[i][0]
        row = (f"{mark} {str(beat(n['at'])):6} {pitch(n['pitch']):4} "
               f"{str(beat(n['duration'])):6} {n['velocity']:.2f}  {n['params']['pick']:.3f}  "
               f"{name}/{e['ref']['event']}")
        c.put(2, y, row[:w-4].ljust(w-4), tint(s,i), ("event",i))
        if w >= 67:
            bars = min(w-57,28)
            level = round(n["velocity"] * bars)
            c.put(54,y,"▰"*level + "·"*(bars-level),tint(s,i),("event",i))


def trace(s, c, w, last):
    e = s.current
    group = s.relatives()
    c.put(2, 3, f"● {'.'.join(family(e))} · {pitch(e['origin']['pitch'])} · {len(group)} instances", MINT)
    gap = max(1,min(4,(last-5)//len(group)))
    items = window(group, s.index, (last-5)//gap)
    for j, i in enumerate(items):
        item = s.events[i]
        y = 5 + gap*j
        base, n = item["inherited"], item["effective"]
        path = "/".join(item["ref"]["path"])
        marker = "◆" if i == s.index else "●"
        branch = "╰" if i == group[-1] else "├"
        row = (f"{branch}─ {marker} {path:15} {pitch(base['pitch']):4} → "
               f"{pitch(n['pitch']):4} @{beat(n['at'])}" + (" *" if item["edit"] else ""))
        c.put(2,y,row[:w-4],tint(s,i),("event",i))
        if gap > 1:
            labels = [op["label"] for op in item["steps"] if op["op"] == "mapNotes"]
            detail = f"{'/'.join(labels) or 'direct'}  pick {n['params']['pick']:.3f}  vel {n['velocity']:.2f}"
            if "transform" in item:
                rule = item["transform"]
                detail = f"{rule['name']}  vel {path_values(item['velocityPath'])}"
            c.put(6,y+1,detail[:w-8],FAINT,("event",i))
            if i != group[-1]:
                for k in range(1,gap):
                    c.put(2,y+k,"│",GRID)


def tracks(s, c, w, last):
    c.put(2,3,"   Track    Mute  Solo   Notes   Output",FAINT)
    gap = max(1,min(5,(last-4)//len(s.tracks)))
    for j, name in enumerate(window(s.tracks, s.name, (last-4)//gap)):
        y = 4 + j*gap
        color = GOLD if name == s.name else INK
        c.put(2,y,("›  " if name == s.name else "   ")+name[:8].ljust(8),color,("track",name))
        for x, op, group in ((14,"mute",s.muted),(20,"solo",s.solo)):
            c.put(x,y,f"[{op[0].upper()}]" if name in group else "[·]",
                  GOLD if name in group else FAINT,("cmd",f"{op} {name}"))
        c.put(27,y,f"{s.names.count(name):4}",color)
        c.put(35,y,"ON" if name in s.audible() else "OFF",MINT if name in s.audible() else FAINT)
        if gap >= 2:
            # Peak velocity per column, including the densest part of a long score.
            peaks = {}
            for i, e in enumerate(s.events):
                if s.names[i] == name:
                    n = e["effective"]
                    x = 4+int(beat(n["at"])*(w-7)/s.length)
                    peaks[x] = max(peaks.get(x, (0, i)), (n["velocity"], i))
            height = min(2, gap-1)
            for x, (level, i) in peaks.items():
                for row in range(height):
                    val = max(0, min(8, round(level*8*height) - row*8))
                    c.put(x,y+height-row," ▁▂▃▄▅▆▇█"[val],
                          tint(s,i) if name in s.audible() else GRID,("event",i))
            for row in range(height):
                c.put(4+int(s.player.at*(w-7)/float(s.length)),y+1+row,"│",MINT)


HELP = [
    "← → notes   ↑ ↓ tracks   [ ] siblings",
    "i edit · a/b compare · Enter apply · Esc undo",
    "Tab field · ↑ ↓ adjust · Backspace reset",
    "Edit: ← → 1/12 beat · drag selected note",
    "Project: k lock off · g gate · G inherit",
    "S keep steps · F freeze · :gestures review",
    "u undo · r redo · :w save · :q quit",
    ":wq save+quit · :q! discard · Ctrl-S/Q",
    "Space play/pause · 0 stop · L loop",
    ":timeline ↑↓ select  ←→ move  f/g bind",
    ":tempo 90 at bar 3 · :seek sec 4",
    ":seek 17/2 · :mute · :solo · 4 tracks",
    "+ - zoom · v V pitch scale · , . pan",
    "Drag grid / divider · f follow · < > split",
    "p in edit: lock pitch / relative interval",
    "t cents=25 glide=50 vib=5,10 · V fine grid",
    ":reload · :review N · :candidate N K",
    ":retarget N [exact|follow] · :drop N",
    "m mark · :select track/siblings/all/clear",
    ":batch invert up chord · :batch transpose 2",
    ":batch shift 1/3 range 0 2 · :batch · :unbatch",
    ":nix · :tools · :tool NAME · :editor",
    ":rules · :rule NAME · :unrule NAME",
    ":rule NAME family · :members",
    ":refresh NAME · :freeze NAME",
    ":why · :order NAME manual-first",
    ":bypass NAME · :enable NAME",
    ":cache · last render and track reuse",
    ":source · :line N · PgUp/Dn scroll",
]


def review(s, c, w, last):
    index = s.review
    check = s.checks[index]
    c.box(0, 2, w, last-1, f"Review {index+1}/{len(s.checks)}", GOLD)
    status = check["code"] or "matched"
    issues = check.get("gestureReport", {}).get("issues", [])
    failed = issues[0] if issues and "id" in issues[0] else None
    if failed:
        status += f" · step {failed['id']} {failed['name']}"
    c.put(2, 3, f"{status} · {check['mode']} · {check['rule']}"[:w-4], GOLD)

    def describe(y, label, item):
        if not item:
            c.put(2, y, f"{label}  —", FAINT)
            return
        note = item["inherited"]
        token = note.get("occurrence", "?")
        c.put(2, y, f"{label} {address(item['ref'])}"[:w-4], INK)
        c.put(4, y+1, f"@{beat(note['at'])}  {pitch(note['pitch'])}  vel {note['velocity']}  id {token}"[:w-6], FAINT)

    describe(4, "Old", check["basis"])
    describe(6, "Now", check["direct"])
    for k, item in enumerate(check["candidates"][:(last-10)//2], 1):
        describe(6+2*k, f"→ {k}", item)
    op = s.layer[index]["edit"]
    fields = {k: v for k, v in op.items() if k not in ("ref", "set", "gestures")}
    if "gestures" in op:
        fields["steps"] = len(op["gestures"])
    fields.update(op.get("set", {}))
    summary = "  ".join(f"{k} {display(v)}" for k, v in fields.items())
    if "transform" in check:
        info = check["transform"]
        summary = f"{info['name']} v{info['version']} · {info['state']}  " + summary
    c.put(2,last-2,summary[:w-4],GOLD)
    total = len(check["candidates"])
    hint = f":candidate {index+1} 1 · {total} found · Esc browse" if total else "Esc choose another note"
    if failed:
        hint = f":dropstep {index+1} {failed['id']} · u undo"
    c.put(2,last-1,hint,MINT)


def wrap_rows(text, limit):
    line, size = [], 0
    for char in text:
        cells = width(char)
        if size + cells > limit or char == "\n":
            yield "".join(line)
            line, size = [], 0
        if char != "\n":
            line.append(char)
            size += cells
    yield "".join(line)


def panel_view(s, c):
    panel = s.panel
    w, h = c.w, c.h
    top = max(4, h//2-2)
    for y in range(top, h):
        c.put(0, y, " "*w)
    label = panel.mode
    if panel.mode == "PREVIEW":
        label += " · Timeline" if panel.preview_label == "timeline" else f" · {len(panel.output)} {panel.preview_label}"
        if panel.listening:
            label += " · " + panel.listening
    elif panel.mode == "NIX":
        label += f" · {len(s.marks) or 1} selected"
    c.box(0, top, w, h-top-1, label, IRIS)
    y = top + 1
    hint = "PgUp/Dn scroll · Esc close"
    if panel.mode == "NIX":
        hint = "^G run  ^L clear  PgUp/Dn scroll  Esc fold"
        text = panel.text[:panel.cursor] + "▏" + panel.text[panel.cursor:]
        rows = list(wrap_rows(text, w-5))
        cursor = next(i for i,row in enumerate(rows) if "▏" in row)
        count = min(len(rows), max(2, (h-top-4)//2))
        start = max(0, min(cursor-count+1, len(rows)-count))
        for i,row in enumerate(rows[start:start+count], start):
            c.put(1, y, "›" if i == cursor else " ", MINT)
            c.put(3, y, row, INK)
            y += 1
        c.put(1, y, "─"*(w-2), GRID)
        y += 1
    elif panel.mode == "REPAIR":
        hint = "↑↓ issue  ←→ choice  Enter preview  Esc " + ("quit" if panel.opening else "back")
    elif panel.mode == "TIMELINE":
        hint = "↑↓ select  ←→ move  Enter seek  Esc close"
    elif panel.mode == "PREVIEW":
        hint = "a/b clip  Space pause  Enter apply  Esc back"
    lines = panel.output or ["selected.pitch · map (n: n.pitch) selection",
                             "apply (n: { pitch = n.pitch + 2; })"]
    wrapped = []
    for row in lines:
        if panel.mode in ("PREVIEW", "TIMELINE", "CONFLICT") and width(row) > w-4:
            target, _, row = row.partition("  ")
            wrapped.extend(wrap_rows(target, w-4))
        wrapped.extend(wrap_rows(row, w-4))
    panel.scroll_limit = max(0, len(wrapped) - (h-2-y))
    offset = min(panel.offset, panel.scroll_limit)
    for row in wrapped[offset:offset+h-2-y]:
        c.put(2, y, row, SKY if panel.mode != "PREVIEW" else GOLD)
        y += 1
    if panel.scroll_limit:
        c.put(w-15, h-2, f" {offset+1}/{panel.scroll_limit+1} ", FAINT)
    c.put(1, h-1, s.message or hint, MINT)


def draw(s,w,h):
    c = Screen(w,h)
    c.grid = c.divider = None
    if w < 48 or h < 16:
        c.put(0,0,"48 × 16 min · " + ("Esc cancel" if s.draft else ":q quit"),GOLD)
        c.put(0,1,":"+s.command if s.command is not None else s.message,INK)
        return c
    wide = w >= 80 and h >= 24
    main = w-min(w-51,max(29,round(w*s.split)))-1 if wide else w
    last = h-3 if wide else h-4
    if w >= 74:
        c.put(1,0,"⢀⣴⠛⣦⡀ NixSynth",MINT)
        c.put(17,0,s.title[:w-62],INK)
    for i,name in enumerate(TABS):
        c.put(w-44+i*11,0,f"{i+1} {name}"+(" ◀" if s.tab == i else "  "),
              MINT if s.tab == i else FAINT,("tab",i))
    p = s.player
    if s.panel.listening != "A" and s.panel.candidate and s.panel.candidate.project is not s.project:
        s = s.panel.candidate
    c.put(1,1,f"[{p.state:6}]",MINT,("cmd","pause" if p.active else "play"))
    c.put(10,1,"[0]",FAINT,("cmd","stop"))
    c.put(14,1,"[Loop]",GOLD if p.loop else FAINT,("cmd","loop"))
    position = (f"Tail +{p.at-float(s.length):.2f}" if p.at > float(s.length)
                else f"{p.at:5.2f}/{int(s.length)}")
    if s.project and s.project.timeline:
        q = Fraction(str(p.at)).limit_denominator(1000000)
        row, bar, group = locate(s.project.timeline["signatures"], q)
        speed = s.bpm.bpm_at(q)
        shown = f"{float(speed):.3f}".rstrip("0").rstrip(".")
        status = (f'{bar}.{group}  {row["numerator"]}/{row["denominator"]}  '
                  f'{shown} BPM  q={p.at:.2f}  {float(seconds(s.bpm, q)):.3f}s')
        if p.at > float(s.length):
            status = f"Tail +{p.at-float(s.length):.2f}  " + status
        c.put(22, 1, status[:w-23], INK)
        if w >= 80 and len(status) < w-39:
            c.put(w-16, 1, "FOLLOW" if s.follow else "FREE", MINT if s.follow else FAINT)
            if p.silent:
                c.put(w-9, 1, "NULL OUT", GOLD)
    else:
        c.put(22,1,f"{position}  {s.bpm} BPM",INK)
    if w >= 62 and not (s.project and s.project.timeline):
        c.put(45,1,"FOLLOW" if s.follow else "FREE",MINT if s.follow else FAINT)
    if p.silent and w >= 66 and not (s.project and s.project.timeline):
        c.put(54,1,"NULL OUT",GOLD)
    grid = f"{100*s.scale:g}¢" if s.scale < 1 else f"{s.scale}st"
    label = (f"{s.name} · {s.start:g}+{s.span:g}b · {grid}" if s.tab == 0
             else ("","Events","Origin","Tracks · monitor")[s.tab])
    if s.review is not None:
        review(s,c,main,last)
    else:
        c.box(0,2,main,last-1,label[:main-18],MINT)
        c.put(main-13,2,f" {s.index+1:03}/{len(s.events):03} ",FAINT)
        (roll, steps, trace, tracks)[s.tab](s,c,main,last)
    e = s.current
    if wide:
        side = w-main-1
        inspector(s,c,main+1,side)
        scope(s,c,main+1,side,last)
        c.divider = main
        c.put(main,(last+2)//2,"⋮",FAINT)
    elif s.draft and s.project:
        at, gate = beat(s.note["at"]), beat(s.note["duration"])
        label = f"@{at}  gate {gate}  off {at+gate}"
        if "playing" in e:
            label += f"  key↑ {beat(e['playing']['keyOff'])}"
        c.put(1,h-3,label,GOLD)
    else:
        n = s.note
        value = (pitch(n["pitch"]),n["params"]["pick"],editable_velocity(e))[s.param]
        c.put(1,h-3,f"{parameters(e)[s.param]} {value}  {address(e['ref'])}",GOLD)
    dirty = "*" if s.saved != s.edit_state() else ""
    if s.result["issues"]:
        text = f"REVIEW{dirty} · {len(s.result['issues'])} pending · :review · :q"
    elif s.draft is None:
        text = "NORMAL"+dirty+"  i edit  Space play  ? help  :q quit"
        if w >= 80:
            text += "   ↑↓ tracks   ←→ notes   :w save"
    elif s.project:
        prior = "gestures" in (s.edit_base.current["edit"] or {})
        commit = ("S keep  F fix gate" if s.needs_freeze else
                  "Enter keep  F freeze" if prior and e.get("gestureReport") else "Enter apply")
        mode = "KEEP OFF" if s.keep_off else "MOVE"
        if s.keep_off and "playing" in e:
            mode = "KEEP SCORE OFF"
        text = f"{mode}{dirty}  a/b  {commit}  Esc cancel"
        if w >= 70:
            text += "  S keep steps" if e.get("gestureReport") and not s.needs_freeze else "  ←→ 1/12  ↑↓ value"
    else:
        text = "EDIT"+dirty+"  a/b clip  Enter apply  Esc cancel"
        if w >= 50:
            text += "  Tab field"
        if w >= 70:
            text += "  ↑↓ value  ←→ shift"
    c.put(1,h-2,text,GOLD if s.draft else MINT)
    status = s.message or ("Wheel ±  drag pan  v/V pitch  < > split" if not s.tab else address(e["ref"]))
    if s.draft is not None and not s.message:
        take = s.panel.listening
        status = (f"Clip {take} · Space pause · a/b restart" if take and p.active
                  else "a original  b draft  Tab field  ↑↓ adjust")
        if s.project and not (take and p.active):
            toggle = "move" if s.keep_off else "lock"
            status = f"k {toggle}  g gate  G reset  t tune  Tab {parameters(e)[s.param]}"
            if not wide:
                status += " " + str((pitch(s.note["pitch"]), s.note["params"]["pick"], editable_velocity(e))[s.param])
    if s.pitch_input is not None:
        value = s.pitch_input[-(w-14):]
        status = s.message or f"Tune {value}▏ cents=25 glide=50 vib=5,10 | gain=0:1,1:0"
    if s.gate_input is not None:
        status = f"Gate (q) {s.gate_input}▏  " + (s.message or "Enter set  Esc back")
    if s.project and not s.message and s.draft is None:
        status = f"m mark [{len(s.marks)}]  :select  :nix  :tools  :source"
        if fine_pitch(e) or motion(s.note):
            status = f"{frequency(s.note):.6f} Hz · {pitch(s.note['pitch'])} · V zoom · i t tune"
        pending = [k for k, v in s.result.get("memberships", {}).items() if v["pending"]]
        if pending:
            status = f":members · :refresh {pending[0]} · :freeze {pending[0]}"
    if "batch" in s.result and not s.message:
        label = "Fixed" if s.result["batch"]["applied"] else "Blocked"
        status = f"{label} · :batch review · :unbatch remove"
    elif s.result["issues"] and not s.message:
        index = next(i for i, item in enumerate(s.checks, 1) if item["code"])
        status = f":retarget {index} to selection · :drop {index}"
    if s.command is not None:
        status = ":"+s.command+"▏"
    c.put(1,h-1,status.replace("\n"," ")[:w-1],INK if s.command is not None else FAINT)
    if s.panel.mode:
        panel_view(s, c)
    if s.help:
        c = Screen(w,h)
        c.grid = c.divider = None
        c.box(0,0,w,h,"Keys · any key closes",MINT)
        for y,row in enumerate(HELP,2):
            c.put(3,y,row)
    return c


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", choices=TABS, help="Print one frame and exit")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--wide", action="store_true", help="Four tracks, 64 beats")
    source.add_argument("--project", type=Path, help="Trusted local project file")
    parser.add_argument("--session", type=Path, help="Read saved edits for this fixture")
    parser.add_argument("--backend", choices=("mpv", "sdl"), default="mpv",
                        help="WAV via mpv (default) or experimental resident SDL3 stream")
    parser.add_argument("--silent", action="store_true", help="Use null audio output")
    args = parser.parse_args()
    try:
        study = Study(args.wide, args.session, args.silent, args.project, backend=args.backend)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    try:
        if args.preview:
            study.tab = TABS.index(args.preview)
            print("\n".join(draw(study,112,30).lines(sys.stdout.isatty())))
        elif sys.stdin.isatty() and sys.stdout.isatty():
            from terminal_io import run
            run(study, draw)
            if study.message.startswith("Saved "):
                print(study.message)
        else:
            parser.error("Open in a terminal or use --preview.")
    finally:
        study.player.close()


if __name__ == "__main__":
    main()
