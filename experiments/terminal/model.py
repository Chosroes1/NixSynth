"""Interaction state for the original fixtures and reviewable projects."""
import copy
from datetime import datetime
from fractions import Fraction
import json
from pathlib import Path
import subprocess

from lab import address, beat, evaluate, read_edits
from expression import amend_gain
from gestures import append_steps, gesture, parse_gesture, snapshot as timing_snapshot
from pluck import plan
from pitch_motion import amend_pitch, fine_pitch, nudge, onset_key, toggle_anchor
from project import Project, TimelineError, drop_step, repair, update
from timeline import markers, open_for_review, parse_position, position, review_reload
from rules import editable_velocity, freeze_family, manual_base, without_rule
from transport import Transport
from panel import Panel


def family(e):
    return e["ref"]["pattern"], e["ref"]["event"]


def track(e):
    path = e["ref"]["path"]
    if "dbl" in path:
        return path[2]
    return path[-1]


class Study:
    def __init__(self, wide=False, session=None, silent=False, project=None, *, backend="mpv"):
        self.module = "../terminal/wide.nix" if wide else "session.nix"
        self.project, layer, pending = open_for_review(project, session) if project else (None, [], None)
        self.marks = set()
        self.panel = Panel()
        self.editor = None
        self.review = None
        self.checks = []
        if self.project:
            data = self.project.resolve(layer)
        else:
            edits = read_edits(session) if session or not wide else []
            data = evaluate(self.module, edits)
        self.title = data["title"]
        self.bpm = self.project.clock if self.project else data["bpm"]
        self.load(data)
        self.player = Transport(self.bpm, self.length, silent, backend=backend,
                                mix=self.project.mix if self.project else None)
        self.index = next((i for i, e in enumerate(self.events) if e["edit"]), 0)
        self.track_anchor = None
        self.muted, self.solo = set(), set()
        self.tab, self.param = 0, 1
        self.undo, self.redo = [], []
        self.saved = self.edit_state()
        self.draft = self.edit_base = self.command = self.drag = None
        self.binding_mode = None
        self.keep_off = self.needs_freeze = False
        self.gate_input = self.pitch_input = None
        self.message = ""
        self.quit = self.help = False
        self.span = min(16., float(self.length))
        self.start = 0.
        self.scale = 1
        self.center = round(onset_key(self.note))
        self.split = 1/3
        self.follow = True
        self.reveal()
        self.show_pending()
        if pending:
            # Even discarding the last stale edit changes the saved session.
            self.saved = None
            self.panel.review_time(self, pending, opening=True)

    def load(self, data):
        result = data["after"]
        if not self.project:
            plan(result, self.bpm)
        events = sorted(result["events"], key=lambda e: beat(e["effective"]["at"]))
        if not events:
            raise ValueError("No notes to select. Use workbench.py review/drop for an empty score.")
        length = beat(result["length"])
        if length <= 0 or any(beat(e["effective"]["at"]) >= length for e in events):
            raise ValueError("Terminal view requires positive length and starts inside the score")
        # The audio renderer and track names must use exactly the same event order.
        self.events, self.result = events, {**result, "events": events}
        self.length = length
        if self.project:
            self.layer = data["changes"]
            self.checks = data["checks"]
            self.names = [e["inherited"]["track"] for e in events]
            self.tracks = data["tracks"]
        else:
            self.names = [track(e) for e in events]
            self.tracks = [name for name in ("high", "air", "low", "sub") if name in self.names]

    def show_pending(self):
        self.review = next((i for i, check in enumerate(self.checks) if check["code"]), None)

    def reload(self):
        if not self.project:
            raise ValueError("Reload requires --project")
        # Do not replace a usable view if source evaluation or validation fails.
        try:
            fresh = Project(self.project.path, timing=self.project.timing)
        except TimelineError:
            if not self.project.timing:
                raise
            review = review_reload(self.project.path, self.project.timing, self.layer, self.project)
            self.panel.review_time(self, review)
            return
        if fresh.id != self.project.id:
            raise ValueError("Project id changed")
        data = fresh.resolve(self.layer)
        ref = self.current["ref"]
        self.load(data)
        self.project = fresh
        self.marks.clear()
        self.title, self.bpm = fresh.title, fresh.clock
        self.player.close()
        self.player = Transport(self.bpm, self.length, self.player.silent,
                                stems=self.player.stems, backend=self.player.backend, mix=fresh.mix)
        self.muted.intersection_update(self.tracks)
        self.solo.intersection_update(self.tracks)
        self.index = next((i for i,e in enumerate(self.events) if e["ref"] == ref), 0)
        self.span = min(self.span, float(self.length))
        self.pan(self.start)
        self.reveal()
        self.undo.clear()
        self.redo.clear()
        self.show_pending()
        self.message = "Reloaded · history reset"

    def resolve_issue(self, index, drop, mode, step=None):
        dest = None if drop else self.current
        layer = (drop_step(self.layer, index, step) if step is not None
                 else repair(self.layer, index, dest, mode))
        data = self.project.resolve(layer)
        if dest and data["checks"][index]["code"]:
            raise ValueError(data["checks"][index]["code"] + " · try explicit exact binding")
        before = self.snapshot()
        self.player.pause()
        self.load(data)
        self.index = next(i for i,e in enumerate(self.events) if e["ref"] == before[1])
        self.undo.append(before)
        self.redo.clear()
        self.reveal()
        self.show_pending()
        self.message = "Dropped" if drop else "Bound to " + address(dest["ref"])
        if step is not None:
            self.message = f"Dropped step {step} · u undo"

    @property
    def current(self):
        return self.events[self.index]

    @property
    def note(self):
        return self.current["effective"]

    @property
    def name(self):
        return self.names[self.index]

    def audible(self):
        return (self.solo or set(self.tracks)) - self.muted

    def relatives(self):
        return [i for i, e in enumerate(self.events) if family(e) == family(self.current)]

    def edits(self):
        if self.project:
            return self.layer
        return [e["edit"] for e in self.events if e["edit"]]

    def edit_state(self):
        return self.edits(), self.project.timing if self.project else None

    def snapshot(self):
        return self.edits(), self.current["ref"], self.param, self.project

    def switch(self, project, data, ref):
        self.load(data)
        if project is not self.project:
            self.project = project
            self.title, self.bpm = project.title, project.clock
            self.player.bpm, self.player.graph = project.clock, project.mix
            self.player.length = float(self.length)
            self.player.at = min(self.player.at, float(self.length))
            self.span = min(self.span, float(self.length))
            self.pan(self.start)
            self.marks.intersection_update(address(e["ref"]) for e in self.events)
            self.muted.intersection_update(self.tracks)
            self.solo.intersection_update(self.tracks)
        self.index = next((i for i,e in enumerate(self.events) if e["ref"] == ref), 0)
        self.reveal()
        self.show_pending()

    def restore(self, snapshot):
        edits, ref, self.param, project = snapshot
        data = project.resolve(edits) if project else evaluate(self.module, edits)
        self.switch(project, data, ref)

    def change(self, change):
        if self.draft is not None and self.panel.listening:
            self.panel.stop_audition(self)
        edits, ref, param, project = self.snapshot()
        if self.project:
            updated = update(edits, self.current, change, self.binding_mode)
            data = self.project.resolve(updated)
            if data["after"]["issues"]:
                raise ValueError(data["after"]["issues"][0]["code"])
            self.load(data)
            self.index = next(i for i,e in enumerate(self.events) if e["ref"] == ref)
            self.reveal()
            return
        updated = [item for item in edits if item["ref"] != ref]
        if len(change) > 1:
            updated.append(change)
        self.restore((updated, ref, param, project))

    def adjust(self, direction, *, pick=None):
        param = self.param
        e = self.current
        old, n = manual_base(e), e["effective"]
        change = copy.deepcopy(e["edit"] or {"ref": e["ref"]})
        if param == 0 and self.project and (fine_pitch(e) or self.scale < 1):
            self.change(nudge(e, change, direction * min(self.scale, 1)) if direction
                        else amend_pitch(e, ["anchor=inherit"]))
            return
        fields = change.setdefault("set", {})
        params = fields.setdefault("params", {})
        # Zero direction explicitly removes only this field's local edit.
        if param == 0:
            value = min(127, max(0, n["pitch"] + direction))
            if not direction:
                fields.pop("pitch", None)
                change.pop("transpose", None)
            elif "pitch" in fields:
                fields["pitch"] = value
            elif value != old["pitch"]:
                change["transpose"] = value - old["pitch"]
            else:
                change.pop("transpose", None)
        else:
            name, target, source, base, step, lo, hi = (
                ("pick", params, n["params"], old["params"], .005, .005, .995)
                if param == 1 else ("velocity", fields, n, old, .01, 0, 1))
            current = editable_velocity(e) if name == "velocity" else source[name]
            value = pick if pick is not None else current + step * direction
            value = round(min(hi, max(lo, value)), 3)
            if direction and abs(value - base[name]) > 1e-12:
                target[name] = value
            else:
                target.pop(name, None)
        if not params:
            del fields["params"]
        if not fields:
            del change["set"]
        self.change(change)

    def pitch_key(self, key):
        if key == "esc":
            self.pitch_input = None
        elif key in ("\r", "\n"):
            tokens = self.pitch_input.split()
            if len(tokens) == 1 and tokens[0].startswith("gain="):
                edit = self.current["edit"] or {"ref": self.current["ref"]}
                self.change(amend_gain(edit, tokens[0][5:]))
                self.param = 2
            else:
                self.change(amend_pitch(self.current, tokens))
                self.param = 0
            self.pitch_input = None
        elif key in ("\x7f", "\b"):
            self.pitch_input = self.pitch_input[:-1]
        elif isinstance(key, tuple) and key[0] == "paste":
            self.pitch_input += key[1].strip()
        elif isinstance(key, str) and len(key) == 1 and key.isprintable():
            self.pitch_input += key

    def pitch_mode(self):
        e = self.current
        if self.project and (fine_pitch(e) or self.scale < 1):
            self.change(toggle_anchor(e))
            self.param = 0
            return
        change = copy.deepcopy(e["edit"] or {"ref": e["ref"]})
        fields = change.setdefault("set", {})
        if "pitch" in fields:
            interval = fields.pop("pitch") - e["inherited"]["pitch"]
            if interval:
                change["transpose"] = interval
            if not fields:
                change.pop("set")
        else:
            change.pop("transpose", None)
            fields["pitch"] = self.note["pitch"]
        self.param = 0
        self.change(change)

    def gate_key(self, key):
        if key == "esc":
            self.gate_input = None
        elif key in ("\r", "\n"):
            try:
                action = parse_gesture("gate=" + self.gate_input)
                if action["amount"]["num"] <= 0:
                    raise ValueError
            except ValueError:
                raise ValueError("Enter a positive gate, e.g. 3/8") from None
            self.change(append_steps(self.current, [action]))
            self.gate_input = None
        elif key in ("\x7f", "\b"):
            self.gate_input = self.gate_input[:-1]
        elif isinstance(key, str) and len(key) == 1 and key.isprintable():
            self.gate_input += key

    def reset_gate(self):
        change = copy.deepcopy(self.current["edit"] or {"ref": self.current["ref"]})
        if "duration" in change.get("set", {}):
            del change["set"]["duration"]
            if not change["set"]:
                del change["set"]
        # Restore duration inheritance without losing any onset movement.
        moves = [dict(a, name="shift") for a in change.pop("gestures", []) if a["name"] != "setGate"]
        if moves:
            change["gestures"] = moves
        if change != (self.current["edit"] or {"ref": self.current["ref"]}):
            self.change(change)
        self.needs_freeze = False

    def move(self, ticks, semitones):
        e = self.current
        start = beat(e["effective"]["at"]) + Fraction(ticks, 12)
        key = e["effective"]["pitch"] + semitones
        if not (0 <= start < self.length and 0 <= key <= 127):
            self.message = "Outside score"
            return
        locked = self.keep_off and ticks != 0
        if self.project and ticks:
            name = "shiftKeepOff" if locked else "shift"
            change = append_steps(e, [gesture(name, Fraction(ticks, 12))])
        else:
            change = copy.deepcopy(e["edit"] or {"ref": e["ref"]})
            if not self.project:
                delta = start - beat(e["inherited"]["at"])
                change.pop("shift", None)
                if delta:
                    change["shift"] = {"num": delta.numerator, "den": delta.denominator}
        if semitones:
            if self.project and (fine_pitch(e) or self.scale < 1):
                change = nudge(e, change, semitones)
            else:
                change.pop("transpose", None)
                if "pitch" in change.get("set", {}):
                    change["set"]["pitch"] = key
                elif key != e["inherited"]["pitch"]:
                    change["transpose"] = key - e["inherited"]["pitch"]
        self.change(change)
        self.needs_freeze |= locked

    def finish_edit(self, key):
        prior = "gestures" in (self.edit_base.current["edit"] or {})
        if key in ("\r", "\n") and self.needs_freeze and not prior:
            self.message = "S keep steps · F fixed gate · Esc cancel"
            return
        self.panel.stop_audition(self)
        if key == "esc":
            self.restore(self.draft)
        else:
            # Legacy Enter keeps the original shift / manual-duration behavior.
            # Once opted into replay, an unrelated tweak must never flatten it.
            if key == "F" or (key != "S" and not prior and self.current.get("gestureReport")):
                self.change(timing_snapshot(self.current, self.note, []))
            if self.edits() != self.draft[0]:
                self.undo.append(self.draft)
                self.redo.clear()
        self.draft = self.edit_base = None
        self.keep_off = self.needs_freeze = False

    def pan(self, start):
        self.start = max(0., min(start, float(self.length)-self.span))

    def reveal(self):
        at = float(beat(self.note["at"]))
        if not self.start <= at < self.start + self.span:
            self.pan(at - self.span/2)
        if abs(self.center - onset_key(self.note)) > 3*self.scale:
            self.center = round(onset_key(self.note) / self.scale) * self.scale

    def zoom(self, factor, anchor=.5):
        span = min(float(self.length), max(1., self.span * factor))
        delta = self.span - span
        self.span = span
        self.pan(self.start + delta*anchor)

    def choose_track(self, name):
        # Keep the original beat through successive track changes. Taking the
        # nearest note's beat each time would drift in a sparse arrangement.
        if self.track_anchor is None:
            self.track_anchor = beat(self.note["at"])
        at = self.track_anchor
        self.index = min((i for i,n in enumerate(self.names) if n == name),
                         key=lambda i: abs(beat(self.events[i]["effective"]["at"]) - at))
        self.reveal()

    def seek(self, at):
        self.player.at = min(max(at, 0.), float(self.length)-.001)
        if not self.start <= self.player.at < self.start+self.span:
            self.pan(self.player.at - self.span/2)
        if self.player.active:
            self.player.play(self)

    def tick(self):
        try:
            if self.player.poll() == "repeat":
                if self.panel.listening:
                    self.panel.audition(self)
                else:
                    self.player.play(self)
            if self.follow and self.player.active and not self.start <= self.player.at < self.start+self.span:
                self.pan(self.player.at)
        except (OSError, ValueError, RuntimeError) as exc:
            self.player.stop()
            self.message = str(exc)

    def save(self, root=None):
        if self.draft is not None:
            raise ValueError("Commit or cancel the draft before saving")
        root = root or Path(__file__).resolve().parents[2] / "out" / "sessions"
        root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        stem = self.project.stem if self.project else self.title.replace(" ", "-")
        path = root / f"{stem}-{stamp}.json"
        edits = self.edits()
        if self.project:
            self.project.save(path, edits)
        else:
            with path.open("x", encoding="utf-8") as f:
                json.dump(edits, f, ensure_ascii=False, indent=2)
                f.write("\n")
        self.saved = self.edit_state()
        self.message = f"Saved {path.name}"
        return path

    def execute(self, text):
        op, _, arg = text.strip().partition(" ")
        if "batch" in self.result and op in (
                "edit", "drop", "dropstep", "retarget", "rule", "refresh", "order", "bypass",
                "enable", "unrule", "freeze", "tool", "nix"):
            raise ValueError("Fixed batch · :batch review · :unbatch before editing")
        if self.result["issues"] and op in ("play", "edit"):
            self.show_pending()
            raise ValueError("Resolve pending changes first · :review")
        if op in ("w", "wq") and not arg:
            self.save()
            self.quit = op == "wq"
        elif op in ("q", "q!") and not arg:
            if op == "q" and self.edit_state() != self.saved:
                self.message = "Unsaved · :wq save / :q! discard"
            else:
                self.quit = True
        elif (op == "batch" or (op == "review" and not arg and "batch" in self.result)) and self.project:
            self.review = None
            self.panel.batch_command(self, arg.strip())
        elif op == "unbatch" and not arg and "batch" in self.result:
            before = self.snapshot()
            self.player.pause()
            self.restore((self.layer[:-1], *before[1:]))
            self.undo.append(before)
            self.redo.clear()
            self.message = "Batch removed · u undo"
        elif op in ("timeline", "tempo", "meter"):
            if not self.project or self.result["issues"]:
                raise ValueError("Requires a project without pending changes")
            self.panel.time_command(self, op, arg.strip())
        elif op in ("nix", "tools", "tool", "rule", "rules", "members", "refresh", "gestures",
                    "order", "bypass", "enable", "why", "cache",
                    "select", "source", "line", "editor"):
            self.panel.command(self, op, arg.strip())
        elif op in ("unrule", "freeze") and self.project:
            before = self.snapshot()
            action = freeze_family if op == "freeze" else without_rule
            new = action(self.layer, arg.strip())
            self.player.pause()
            self.restore((new, *before[1:]))
            self.undo.append(before)
            self.redo.clear()
            label = "Fixed members of" if op == "freeze" else "Detached"
            self.message = f"{label} {arg} · u undo"
        elif op == "reload":
            self.reload()
        elif op in ("review", "candidate", "retarget", "drop", "dropstep"):
            args = arg.split()
            if not self.checks:
                raise ValueError("No changes to review")
            index = int(args[0]) - 1 if args else next(
                (i for i,c in enumerate(self.checks) if c["code"]), 0)
            if not 0 <= index < len(self.checks):
                raise ValueError("Unknown change number")
            if op == "review":
                self.review = index
            elif op == "dropstep":
                if len(args) != 2:
                    raise ValueError(":dropstep CHANGE STEP")
                self.resolve_issue(index, True, None, int(args[1]))
            elif op == "candidate":
                candidates = self.checks[index]["candidates"]
                choice = int(args[1]) - 1 if len(args) > 1 else 0
                if not 0 <= choice < len(candidates):
                    raise ValueError("Unknown candidate")
                ref = candidates[choice]["ref"]
                self.index = next(i for i,e in enumerate(self.events) if e["ref"] == ref)
                self.reveal()
                self.review = None
            else:
                if not args or (args[1:] and (op == "drop" or args[1:] not in (["exact"], ["follow"]))):
                    raise ValueError(":retarget N [exact|follow] or :drop N")
                self.resolve_issue(index, op == "drop", args[1] if len(args) > 1 else None)
        elif op in ("mute", "solo"):
            name = arg or self.name
            if name not in self.tracks:
                raise ValueError("Tracks: " + " ".join(self.tracks))
            group = self.muted if op == "mute" else self.solo
            group.symmetric_difference_update([name])
            if self.player.active:
                self.player.play(self)
        elif op == "seek":
            if arg.startswith("bar ") and self.project:
                _, q = parse_position(markers(self.project)["signatures"], arg.split())
                if q is None:
                    raise ValueError("Position outside beat group")
            elif arg.startswith("sec "):
                q = position(self.bpm, Fraction(arg[4:]))
            else:
                q = Fraction(arg)
            self.seek(float(q))
        elif op == "play":
            if not self.player.active:
                self.player.play(self)
        elif op == "pause":
            self.player.pause()
        elif op == "stop":
            self.player.stop()
            self.pan(0.)
        elif op == "loop":
            self.player.loop = not self.player.loop
        elif op == "help":
            self.help = True
        elif op == "edit":
            if arg and (not self.project or arg not in ("follow", "exact")):
                raise ValueError("Use :edit follow or :edit exact with --project")
            self.player.pause()
            self.review = None
            self.binding_mode = arg or None
            # Changes replace the evaluated event list, so the original take
            # survives shifts and reordering without another Nix evaluation.
            self.edit_base = copy.copy(self)
            self.panel.position = self.player.at
            self.draft = self.snapshot()
        elif op in ("undo", "redo"):
            source, dest = (self.undo, self.redo) if op == "undo" else (self.redo, self.undo)
            if source:
                self.player.pause()
                snap = self.snapshot()
                self.restore(source[-1])
                source.pop()
                dest.append(snap)
        else:
            self.message = "Unknown command · :help"

    def action(self, key):
        self.message = ""
        try:
            self.handle(key)
        except (ValueError, OSError, ZeroDivisionError, OverflowError, subprocess.CalledProcessError) as exc:
            self.message = str(exc)

    def handle(self, key):
        if key not in ("up", "down") and not (isinstance(key, tuple) and key[0] == "track"):
            self.track_anchor = None
        if self.panel.mode:
            self.panel.handle(self, key)
            return
        if self.help:
            self.help = False
            return
        if self.command is not None:
            if key == "esc":
                self.command = None
            elif key in ("\r", "\n"):
                text, self.command = self.command, None
                self.execute(text)
            elif key in ("\x7f", "\b"):
                self.command = self.command[:-1]
            elif isinstance(key, str) and len(key) == 1 and key.isprintable():
                self.command = (self.command + key)[:80]
            return
        if self.review is not None and key != ":":
            self.review = None
            if key == "esc":
                return
        if self.pitch_input is not None:
            self.pitch_key(key)
            return
        if self.gate_input is not None:
            self.gate_key(key)
            return
        if key == "\t":
            self.param = (self.param+1) % 3
            return
        if isinstance(key, tuple) and key[0] == "param":
            self.param = key[1]
            return
        if self.draft is not None:
            if key in ("a", "b", " "):
                self.panel.audition(self, key)
            elif self.project and key == "k":
                self.keep_off = not self.keep_off
            elif self.project and key == "t":
                self.pitch_input = ""
            elif self.project and key == "g":
                self.gate_input = ""
            elif self.project and key == "G":
                self.reset_gate()
            elif key in ("esc", "\r", "\n") or (key in ("S", "F") and self.current.get("gestureReport")):
                self.finish_edit(key)
            elif key in ("up", "down", "\x7f", "\b"):
                self.adjust({"up": 1, "down": -1}.get(key, 0))
            elif key == "p":
                self.pitch_mode()
            elif isinstance(key, tuple) and key[0] == "pick":
                self.param = 1
                self.adjust(1, pick=key[1])
            elif isinstance(key, tuple) and key[0] == "move":
                self.move(*key[1])
            elif key in ("left", "right"):
                self.move(1 if key == "right" else -1, 0)
            else:
                self.message = ("S keep steps · F fixed gate" if self.needs_freeze else "Enter commit") + " · Esc cancel"
            return
        if isinstance(key, tuple):
            kind, value = key
            if kind == "event":
                self.index = value
                self.reveal()
            elif kind == "tab":
                self.tab = value
            elif kind == "track":
                self.choose_track(value)
            elif kind == "pick":
                self.message = "i to edit pick"
            elif kind == "cmd":
                self.execute(value)
            elif kind == "marker" and not self.result["issues"]:
                row, ticks = value
                if ticks:
                    self.panel.move_marker(self, row, ticks)
                else:
                    self.panel.list_markers(self, row)
            elif kind == "seek":
                self.seek(value)
        elif key == "m" and self.project:
            self.marks.symmetric_difference_update([address(self.current["ref"])])
            self.message = f"{len(self.marks)} marked · :select clear"
        elif key == ":":
            self.command = ""
        elif key in ("1", "2", "3", "4"):
            self.tab = int(key) - 1
        elif key in ("left", "right", "h", "l", "[", "]"):
            group = self.relatives() if key in ("[", "]") else [
                i for i, name in enumerate(self.names) if name == self.name]
            step = 1 if key in ("right", "l", "]") else -1
            self.index = group[(group.index(self.index) + step) % len(group)]
            self.reveal()
        elif key in ("up", "down"):
            offset = -1 if key == "up" else 1
            self.choose_track(self.tracks[(self.tracks.index(self.name)+offset) % len(self.tracks)])
        elif key in ("+", "=", "-"):
            self.zoom(2 if key == "-" else .5)
        elif key in (",", "."):
            self.follow = False
            self.pan(self.start + self.span * (.5 if key == "." else -.5))
        elif key in ("v", "V"):
            scales = ([.01, .05, .1, .25, .5] if self.project else []) + [1, 2, 4, 8]
            index = scales.index(self.scale) + (1 if key == "v" else -1)
            self.scale = scales[max(0, min(index, len(scales)-1))]
            self.center = round(onset_key(self.note) / self.scale) * self.scale
        elif key in ("<", ">"):
            self.split = max(.2, min(.65, self.split + (.05 if key == "<" else -.05)))
        elif key == "f":
            self.follow = not self.follow
        elif key in ("q", "\x03"):
            self.message = ":q quit · :w save · ? help"
        elif key == " ":
            self.execute("pause" if self.player.active else "play")
        else:
            command = {"i": "edit", "?": "help", "\x13": "w", "\x11": "q",
                       "u": "undo", "r": "redo", "0": "stop", "L": "loop"}.get(key)
            if command:
                self.execute(command)
