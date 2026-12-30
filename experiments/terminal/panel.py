"""An in-memory Nix draft and a modal, reversible audition."""
import copy
from fractions import Fraction
import json
from pathlib import Path
import subprocess

from batch import operation, preview_batch
from lab import address, display
from rules import velocity_path
from scratch import preview, preview_policy, preview_refresh, preview_rule
from transport import audition_window
from pluck import frame
from project import TimelineError
from tempo_map import rational
from timeline import (MarkerReview, compare_time, coordinate, describe_marker, exact, markers,
                      parse_patch, preview as preview_time, tempo_definition)


def brief(value):
    if isinstance(value, list) and value and all(type(x) in (int, float) and -1 <= x <= 1 for x in value):
        # Keep endpoints and show both curves on narrow terminals.
        points = [value[round(i*(len(value)-1)/12)] for i in range(13)]
        return "".join("▁▂▃▄▅▆▇█"[round((x+1)*3.5)] for x in points)
    return display(value)


def describe(delta):
    return ", ".join(f"{field} {brief(a)} → {brief(b)}" for field,(a,b) in delta.items())


def path_values(path):
    return " → ".join(f"{row['value']:.4g}" for row in path)


def path_label(row):
    if row["step"] == "rule":
        return row["name"]
    if row["step"] == "bypass":
        return "bypass " + row["name"]
    return row["step"]


def labeled_values(path):
    return " → ".join(f"{path_label(row)} {row['value']:.4g}" for row in path)


def member_lines(groups):
    def number(value):
        return "–" if value is None else f"{value:.4g}"

    lines = []
    for name, group in groups.items():
        scope = group["family"]
        lines.append(f"{name} · {scope['track']} / {scope['pattern']} / {scope['event']}")
        if group["pending"]:
            lines.append(f":refresh {name} · :freeze {name}")
        lines.append("old → inherited → rule → current [→ proposed]")
        for row in group["members"]:
            values = [row[k] for k in ("old", "inherited", "computed", "effective")]
            if "proposed" in row:
                values.append(row["proposed"])
            lines.append(f"{row['state']} · {row['target']} · {row['mode']}")
            detail = " → ".join(map(number, values))
            lines.append(f"  {detail}" + (f" · {row['code']}" if row["code"] else ""))
    return lines or ["No dynamic rules · :rule NAME family"]


def cache_lines(report):
    if report is None:
        return ["No completed render yet · Space to play"]
    size = (report["sampleBytes"] + report["mixBytes"]) / 2**20
    source = "SDL3" if report.get("backend") == "sdl" else "WAV"
    lines = [f"{source} {report['readyMs']:.1f} ms · PCM {size:.1f} MiB",
             f"Gain {report['gain']:.4f} · mix " + ("reused" if report["mixReused"] else "rendered")]
    if "mix" in report:
        route = report["mix"]
        count = sum(b-a for a,b in route["intervals"])
        lines.append(f'Bus · {count}/{route["frames"]} frames · tail {route["tailFrames"]}')
    if "driver" in report:
        state = "opened" if report["opened"] else "reused"
        lines.append(f"{report['driver']} · {state} · {report['submittedFrames']} frames")
    if report.get("window"):
        start, end = report["window"]
        lines.append(f"Clip [{start}, {end}) · {end-start} frames")
    for version in ("current", "partner"):
        if not report[version]:
            continue
        tracks = report[version]["tracks"]
        hits = sum(t["action"] == "reused" for t in tracks.values())
        lines.append(f"{version} · {hits}/{len(tracks)} tracks reused")
        for name, row in tracks.items():
            detail = "reused"
            if row["action"] == "rendered":
                a,b = row["window"]
                detail = (f"{row['synthesized']}/{row['voices']} voices · "
                          f"{', '.join(row['reasons'])} · [{a}, {b})")
            lines.append(f"  {name} · {detail}")
    return lines


def affected_notes(before, after, changed):
    """A move, mute or velocity change can rearticulate the neighbors."""
    previous = {address(e["ref"]): e.get("playing") for e in before.events}
    affected = changed | {address(e["ref"]) for e in after.events
                          if previous.get(address(e["ref"])) != e.get("playing")}
    return (e for song in (before, after) for e in song.events if address(e["ref"]) in affected)


class Panel:
    def __init__(self):
        self.mode = None
        self.text = ""
        self.cursor = 0
        self.output = []
        self.offset = self.scroll_limit = 0
        self.candidate = self.listening = None
        self.review = None
        self.opening = False

    def show(self, mode, lines):
        self.mode, self.output, self.offset = mode, lines, 0
        self.scroll_limit = 0

    def insert(self, text):
        if len(self.text) + len(text) > 16384:
            raise ValueError("Draft exceeds 16K characters")
        self.text = self.text[:self.cursor] + text + self.text[self.cursor:]
        self.cursor += len(text)
        self.output, self.offset = [], 0

    def run(self, study, tool=None, rule=None, mode=None, family=None, refresh=False, policy=None):
        targets = study.marks or {address(study.current["ref"])}
        if policy:
            report, revised = preview_policy(study.project, study.result, study.layer, rule, policy)
        elif refresh:
            report, revised = preview_refresh(study.project, study.result, study.layer, rule)
        elif rule is not None:
            report, revised = preview_rule(study.project, study.result, study.layer, targets, rule, mode,
                                           family=family)
        else:
            report, revised = preview(study.project, study.result, study.layer, targets,
                                      expression=self.text if tool is None else None, tool=tool)
        if revised is None:
            lines = ["No changes"]
            if "value" in report:
                text = json.dumps(report["value"], ensure_ascii=False, indent=2)
                lines = text[:65536].splitlines()
                if len(text) > 65536:
                    lines.append("Output truncated · use workbench.py scratch for full JSON")
            self.show("NIX", lines)
            return
        changed = {row["target"] for row in report["diff"]}
        if policy:
            changed = {row["target"] for row in report["diff"]
                       if row["changes"]["velocity"][0] != row["changes"]["velocity"][1]} or changed
        lines = []
        for row in report["diff"]:
            detail = describe(row["changes"])
            if policy:
                detail = "  ".join(label + " " + labeled_values(row[k]) for label, k in
                                  (("A", "before"), ("B", "after")))
            elif rule is not None:
                info = row["transform"]
                detail = (f"{rule} v{info['version']} · {row['mode']} · {info['state']} · "
                          f"computed {info['velocity']:.4g} · {detail}")
            lines.append(row["target"] + "  " + detail)
        label = policy or ("new members" if refresh else "family" if family else "selected")
        self.preview_notes(study, revised, changed, label, lines)

    def preview_notes(self, study, revised, changed, label, lines):
        # Keep the live layer, undo stack and transport position intact until commit.
        candidate = copy.copy(study)
        candidate.load(revised)
        candidate.index = next(i for i,e in enumerate(candidate.events) if e["ref"] == study.current["ref"])
        self.candidate = candidate
        self.revised = revised
        affected = affected_notes(study, candidate, changed)
        self.start, self.window = audition_window(affected, study.bpm, study.length)
        study.player.pause()
        self.position = study.player.at
        self.preview_label = label
        self.show("PREVIEW", lines)

    def batch_command(self, study, arg):
        if not arg:
            report = study.result.get("batch")
            if not report:
                raise ValueError(":batch invert up chord / transpose 2 family / shift 1/3 range 0 2")
            lines = [display(report["operation"]) + " · " + report.get("reason", "applied"),
                     display(report["query"])]
            if "anchorError" in report:
                lines.append(report["anchorError"])
            if "detail" in report:
                lines.append(report["detail"])
            for row in report["members"]:
                lines.append(row["target"] + "  " + row["state"] + " " + ", ".join(row.get("changed", [])))
                for field in ("saved", "current", "output"):
                    if field in row:
                        note = row[field]
                        lines.append(f'  {field} @{display(note["at"])} pitch {note["pitch"]} · '
                                     f'{note["occurrence"] or "-"} · {display(note["identity"])}')
            lines += ["added  " + key for key in report["added"]]
            lines += ["neighbor  " + key for key in report.get("neighbors", [])]
            self.show("BATCH", lines)
            return
        words = arg.split()
        if len(words) < 2:
            raise ValueError(":batch transpose N | shift Q | invert up|down [chord|family|range START END]")
        name, value, *scope = words
        if name == "shift":
            value = Fraction(value)
        elif name == "transpose":
            value = int(value)
        if not scope:
            if not study.marks:
                raise ValueError("Mark notes with m or specify chord, family or range START END")
            options = dict(targets=sorted(study.marks))
        elif scope in (["chord"], ["family"]):
            options = {scope[0]: address(study.current["ref"])}
        elif len(scope) == 3 and scope[0] == "range":
            options = dict(span=(Fraction(scope[1]), Fraction(scope[2])))
        else:
            raise ValueError("Use marks or specify chord, family or range START END")
        revised = preview_batch(study.project, study.layer, study.result, operation(name, value), **options)
        report = revised["after"]["batch"]
        if not report["applied"]:
            raise ValueError(report.get("detail", report["reason"]))
        lines = []
        for row in report["members"]:
            a, b = row["current"], row["output"]
            field = "at" if name == "shift" else "pitch"
            lines.append(row["target"] + "  " + describe({field: [a[field], b[field]]})
                         + (" · muted" if a["muted"] else ""))
        targets = {row["target"] for row in report["members"]}
        label = "fixed · " + name
        if report["neighbors"]:
            label += f' · {len(report["neighbors"])} neighbors'
        self.preview_notes(study, revised, targets, label, lines)

    def list_markers(self, study, selected=None):
        table = markers(study.project)
        rows = self.rows = table["signatures"] + table["speeds"]
        self.row = rows.index(selected) if selected else 0
        lines = [f'{r["id"]} · {describe_marker(r)}' for r in rows]
        # Keep the selected row and controls visible even on a narrow screen.
        self.show("TIMELINE", ["› " + lines[self.row],
                  "←/→ move · Enter seek · tempo +/- BPM",
                  "f fixed q · g follow group · ↑/↓ select",
                  "c tempo curve · step → q → seconds", "",
                  *lines, "", ":meter 7/8 2+2+3 at bar 2",
                  ":tempo 90 at bar 3 beat 2 offset 1/2 as slow",
                  ":tempo drop NAME · :meter drop NAME"])

    def marker_key(self, study, key):
        row = self.rows[self.row]
        if key in ("up", "down"):
            index = (self.row + (1 if key == "down" else -1)) % len(self.rows)
            self.list_markers(study, self.rows[index])
        elif key in ("\r", "\n"):
            self.mode = None
            study.seek(float(rational(row["at"])))
        elif key in ("left", "right"):
            self.move_marker(study, row, 1 if key == "right" else -1)
        elif "bpm" in row and key in ("+", "-", "f", "g", "c"):
            change = tempo_definition(row)
            q = rational(row["at"])
            if key == "c":
                axis = {None: "q", "q": "seconds", "seconds": None}[change.pop("ramp", None)]
                if axis:
                    change["ramp"] = axis
            elif key in ("+", "-"):
                change["bpm"] = exact(rational(row["bpm"]) + (1 if key == "+" else -1))
            else:
                change["position"] = exact(q) if key == "f" else coordinate(markers(study.project)["signatures"], q)
            self.time_patch(study, {"tempos": {row["id"]: change}})

    def move_marker(self, study, row, steps):
        if "bpm" in row:
            q = rational(row["at"]) + Fraction(steps, 12)
            if q < 0:
                raise ValueError("Negative tempo position")
            pos = row["position"]
            if isinstance(pos, dict) and "bar" in pos:
                pos = coordinate(markers(study.project)["signatures"], q)
            else:
                pos = exact(q)
            patch = {"tempos": {row["id"]: dict(tempo_definition(row), position=pos)}}
        else:
            change = dict(groups=row.get("grouping", row["groups"]), denominator=row["denominator"])
            if "pickup" in row:
                raise ValueError("A pickup must stay at bar 0")
            if "short" in row:
                change["short"] = row["short"]
            if "q" in row:
                change["q"] = exact(rational(row["at"]) + Fraction(steps, 12))
            else:
                change["bar"] = row["bar"] + steps
            patch = {"meters": {row["id"]: change}}
        self.time_patch(study, patch)

    def time_command(self, study, op, arg):
        if op == "timeline":
            self.list_markers(study)
        else:
            self.time_patch(study, parse_patch(study.project, op, arg))

    def time_patch(self, study, patch):
        cursor = Fraction(str(study.player.at)).limit_denominator(1000000)
        try:
            result = preview_time(study.project, study.result, study.layer, patch, cursor)
        except TimelineError as exc:
            self.review_time(study, MarkerReview(study.project, study.layer, patch, exc.issues))
            return
        self.time_preview(study, *result)

    def review_time(self, study, review, opening=False):
        study.player.pause()
        self.opening = opening
        if not all(i["options"] for i in review.issues):
            self.show("CONFLICT", [json.dumps(i, ensure_ascii=False) for i in review.issues])
            return
        self.review = review
        self.issue_index = 0
        self.decisions = [None] * len(review.issues)
        self.show_choices()

    def show_choices(self):
        i = self.issue_index
        issue = self.review.issues[i]
        lines = [f'{i+1}/{len(self.decisions)} · {issue["code"]} · {issue["kind"]}.{issue["id"]}']
        if issue["code"] == "changed-marker":
            for key in ("expected", "current", "after"):
                lines.append(key + " · " + json.dumps(issue[key], ensure_ascii=False))
        else:
            lines.append(f'{rational(issue["bpm"])} BPM · {json.dumps(issue["position"])}')
        def describe(choice):
            value = issue["options"][choice]
            if issue["code"] == "changed-marker":
                return json.dumps(value, ensure_ascii=False)
            return describe_marker(dict(tempo_definition(issue), **value) if choice != "step"
                                   else dict(value, bpm=issue["bpm"]))
        selected = self.decisions[i]
        lines.insert(1, "› " + (selected + " · " + describe(selected) if selected else "←/→ choose a repair"))
        lines += [f'{name} · {describe(name)}' for name in issue["options"]]
        self.show("REPAIR", lines)

    def repair_key(self, study, key):
        i = self.issue_index
        issues = self.review.issues
        if key in ("up", "down"):
            self.issue_index = (i + (1 if key == "down" else -1)) % len(issues)
        elif key in ("left", "right"):
            options = list(issues[i]["options"])
            index = options.index(self.decisions[i]) if self.decisions[i] else (-1 if key == "right" else 0)
            self.decisions[i] = options[(index + (1 if key == "right" else -1)) % len(options)]
        elif key in ("\r", "\n"):
            if None in self.decisions:
                self.issue_index = self.decisions.index(None)
                study.message = "Choose a repair with ←/→"
            else:
                choices = {}
                for issue, choice in zip(issues, self.decisions, strict=True):
                    choices.setdefault(issue["kind"], {})[issue["id"]] = choice
                cursor = Fraction(str(study.player.at)).limit_denominator(1000000)
                try:
                    project = self.review.repair(choices)
                except TimelineError as error:
                    self.show_choices()
                    self.output[0:0] = [json.dumps(e, ensure_ascii=False) for e in error.issues]
                    return
                result = compare_time(study.project, study.result, self.review.layer, project, cursor)
                self.time_preview(study, *result)
                return
        else:
            return
        self.show_choices()

    def time_preview(self, study, report, project, revised):
        cursor = rational(report["cursor"])
        if report["issues"]:
            details = [i["code"] + " · " + (address(i["ref"]) if "ref" in i else i["reason"])
                       for i in report["issues"]]
            if self.review:
                self.show_choices()
                self.output[0:0] = details
            else:
                self.show("CONFLICT", details)
            return
        if not report["markers"] and not self.review:
            study.message = "No marker changes"
            return
        candidate = copy.copy(study)
        candidate.project, candidate.bpm = project, project.clock
        candidate.title = project.title
        candidate.load(revised)
        candidate.index = next((i for i,e in enumerate(candidate.events) if e["ref"] == study.current["ref"]), 0)
        candidate.review = None
        candidate.span = min(candidate.span, float(candidate.length))
        candidate.pan(candidate.start)

        def times(key):
            return " → ".join(f'{float(rational(report[k][key])):.3f}s' for k in ("before", "after"))
        lines = [f'Cursor q={cursor} · {times("cursorSeconds")} · Score {times("scoreSeconds")}']
        if self.review:
            lines += [f'{issue["kind"]}.{issue["id"]} · {choice}'
                      for issue,choice in zip(self.review.issues, self.decisions, strict=True)]
        for change in report["markers"]:
            a, b = map(describe_marker, (change["old"], change["new"]))
            lines.append(f'{change["id"]} · {a} → {b}')
        lines += [f'{len(report["affected"])} notes changed in value or timing', *report["affected"]]
        # Center both takes on the same passage even if a meter edit moved a tempo.
        changes = [c for c in report["markers"] if c["kind"] == "speeds"] or report["markers"]
        anchor = min((rational(c[side]["at"]) for c in changes for side in ("old", "new") if c[side]),
                     default=cursor)
        limit = min(study.length, candidate.length)
        self.start = max(Fraction(0), min(anchor, limit)-2)
        self.stop = min(anchor+4, limit)
        study.player.pause()
        self.position = study.player.at
        self.candidate, self.revised = candidate, revised
        self.preview_label = "timeline"
        self.show("PREVIEW", lines)

    def stop_audition(self, study):
        study.player.pause()
        if study.project:
            study.player.bpm, study.player.graph = study.bpm, study.project.mix
            study.player.length = float(study.length)
        study.player.at = self.position
        self.listening = None

    def finish(self, study, commit):
        self.stop_audition(study)
        if commit:
            before = study.snapshot()
            study.switch(self.candidate.project, self.revised, self.candidate.current["ref"])
            study.undo.append(before)
            study.redo.clear()
            study.message = ("Timeline applied · u undo" if self.preview_label == "timeline" else
                             f"Applied {len(self.output)} changes · u undo")
        else:
            study.message = "Cancelled"
        self.mode = self.candidate = self.revised = None
        self.output = []
        if self.review and not commit:
            self.show_choices()
        else:
            if self.review and self.review.reload:
                study.undo.clear()
                study.redo.clear()
                study.marks.clear()
                study.message = "Repaired session · history reset · :w save"
            self.review = None
            self.opening = False

    def audition(self, study, key=None):
        if key == " " and study.player.active:
            study.player.pause()
            return
        if study.draft is not None:
            before, after = study.edit_base, study
            self.start, self.window = audition_window(
                affected_notes(before, after, {address(after.current["ref"])}), study.bpm, study.length)
        else:
            before, after = study, self.candidate
        if key is not None:
            self.listening = "A" if key == "a" else "B"
        current, partner = (after, before) if self.listening == "B" else (before, after)
        if before.project is not after.project:
            study.player.bpm, study.player.graph = current.bpm, current.project.mix
            study.player.length = float(current.length)
            self.window = frame(self.start, current.bpm), frame(self.stop, current.bpm)
        study.player.play(current, partner, window=self.window)

    def handle(self, study, key):
        if key in ("pgup", "pgdn"):
            self.offset = max(0, min(self.scroll_limit, self.offset + (1 if key == "pgdn" else -1)))
        elif self.mode == "PREVIEW":
            if key in ("esc", "\r", "\n"):
                self.finish(study, key != "esc")
            elif key in (" ", "a", "b"):
                self.audition(study, key)
        elif key == "esc":
            if self.opening:
                study.quit = True
            self.mode = self.review = None
        elif self.mode == "TIMELINE":
            self.marker_key(study, key)
        elif self.mode == "REPAIR":
            self.repair_key(study, key)
        elif self.mode == "NIX":
            if key == "\x07":
                try:
                    self.run(study)
                except (ValueError, OSError, OverflowError, subprocess.CalledProcessError) as exc:
                    lines = str(exc).splitlines()
                    self.show("NIX", [lines[-1].strip(), *lines[:-1]] if lines else ["Nix error"])
            elif key == "\x0c":
                self.text, self.cursor, self.output = "", 0, []
            elif key in ("left", "right"):
                self.cursor = max(0, min(len(self.text), self.cursor + (1 if key == "right" else -1)))
            elif key in ("up", "down"):
                rows = self.text.split("\n")
                row = self.text.count("\n", 0, self.cursor)
                col = self.cursor - self.text.rfind("\n", 0, self.cursor) - 1
                dest = min(len(rows)-1, max(0, row + (1 if key == "down" else -1)))
                self.cursor = sum(len(line)+1 for line in rows[:dest]) + min(col, len(rows[dest]))
            elif key in ("\x7f", "\b") and self.cursor:
                self.text = self.text[:self.cursor-1] + self.text[self.cursor:]
                self.cursor -= 1
                self.output = []
            elif key in ("\r", "\n"):
                self.insert("\n")
            elif isinstance(key, tuple) and key[0] == "paste":
                self.insert(key[1])
            elif isinstance(key, str) and len(key) == 1 and key.isprintable():
                self.insert(key)

    def command(self, study, op, arg):
        if op == "cache":
            self.show("CACHE", cache_lines(study.player.report))
            return
        p = study.project
        if not p:
            raise ValueError("Requires --project")
        review = study.review
        study.review = None
        target = address(study.current["ref"])
        pos = p.sources.get(target)
        if op == "gestures":
            if arg:
                raise ValueError("Use :gestures on the selected note")
            if review is not None:
                check = study.checks[review]
                report = check.get("gestureReport")
                target = address(check["ref"])
            else:
                report = study.current.get("gestureReport")
            lines = [target]
            if report:
                lines.append("Start @" + display(report["timing"]["before"]["at"])
                             + "  off " + display(report["timing"]["before"]["off"]))
                actions = {"shift": "move", "shiftKeepOff": "lock", "setGate": "gate"}
                for step in report["steps"]:
                    label = f"{step['id']} {actions[step['name']]}"
                    if step["status"] == "blocked":
                        reason = ", ".join(i["code"] for i in step["issues"]) or "upstream " + ", ".join(step["upstream"])
                        lines.append(f"{label} blocked · {reason}")
                        continue
                    entry = step["entry"]
                    n = entry["output"]
                    at, gate = rational(n["at"]), rational(n["duration"])
                    amount = next(iter(entry["params"].values()))
                    lines.append(f"{label}={display(amount)}  @{at}  gate {gate}  off {at+gate}")
            else:
                lines.append("No timing steps applied")
            self.show("GESTURES", lines)
        elif op == "select":
            if arg == "clear":
                study.marks.clear()
            elif arg in ("all", "track", "siblings"):
                indices = {"all": range(len(study.events)), "track": [
                    i for i,name in enumerate(study.names) if name == study.name],
                    "siblings": study.relatives()}[arg]
                study.marks = {address(study.events[i]["ref"]) for i in indices}
            else:
                raise ValueError(":select track / siblings / all / clear")
            study.message = f"{len(study.marks)} marked"
        elif op == "nix":
            if arg:
                self.text, self.cursor = arg, len(arg)
            self.show("NIX", [])
        elif op == "tools":
            self.show("TOOLS", [":tool " + name for name in p.tools] or ["No project tools"])
        elif op == "tool":
            self.run(study, tool=arg)
        elif op == "rule":
            args = arg.split()
            family = len(args) >= 2 and args[1] == "family"
            if family:
                args.pop(1)
            if not args or args[1:] not in ([], ["exact"], ["follow"]):
                raise ValueError(":rule NAME [family] [exact|follow]")
            self.run(study, rule=args[0], mode=args[1] if len(args) > 1 else None,
                     family=target if family else None)
        elif op == "members":
            self.show("MEMBERS", member_lines(study.result.get("memberships", {})))
        elif op == "refresh":
            self.run(study, rule=arg, refresh=True)
        elif op in ("order", "bypass", "enable"):
            args = arg.split()
            if op == "order":
                if len(args) != 2 or args[1] not in ("rule-first", "manual-first"):
                    raise ValueError(":order NAME rule-first|manual-first")
                self.run(study, rule=args[0], policy=args[1])
            else:
                self.run(study, rule=arg, policy=op)
        elif op == "why":
            event = study.current
            info = event.get("transform")
            lines = [target]
            if info:
                order = info.get("order", "rule-first")
                lines.append(f"{info['name']} v{info['version']} · {order} · {info['state']}")
            lines.extend(f"{path_label(step):16} {step['value']:.5g}" for step in velocity_path(event))
            lines.append(f"final velocity   {event['effective']['velocity']:.5g}")
            if study.result["issues"]:
                lines.append("Pending changes · :review")
            self.show("VELOCITY", lines)
        elif op == "rules":
            lines = [f":rule {name} · v{col['version']}" for name, col in p.velocity_rules.items()]
            notes = {address(e["ref"]): e for e in study.events}
            for i, check in enumerate(study.checks, 1):
                if "transform" not in check:
                    continue
                info, key = check["transform"], address(check["ref"])
                line = f"#{i} {info['name']} v{info['version']} · {check['mode']} · {key} · "
                if info["state"] == "blocked":
                    line += check["code"] or "group blocked"
                else:
                    e = notes[key]
                    line += (f"{path_values(e['velocityPath'])} · {info.get('order', 'rule-first')} "
                             f"· {info['state']}")
                lines.append(line)
            self.show("RULES", lines or ["No project velocity rules"])
        elif op == "editor":
            if arg not in ("", "entry"):
                raise ValueError("Use :editor or :editor entry")
            study.player.pause()
            study.editor = pos if pos and not arg else dict(file=str(p.path), line=1)
        elif op == "source":
            if not pos:
                raise ValueError("No source hint · :editor opens entry file")
            path, line = Path(pos["file"]), pos["line"]
            rows = path.read_text(encoding="utf-8").splitlines()
            self.show("SOURCE", [f"{path.relative_to(p.path.parent)}:{line}  ·  :line {line}"] +
                      [f"{'>' if i == line else ' '} {i:4}  {rows[i-1]}"
                       for i in range(max(1, line-2), min(len(rows), line+2)+1)])
        elif op == "line":
            file = pos["file"] if pos else str(p.path)
            name, _, number = arg.rpartition(" ")
            if name:
                file = str((p.path.parent/name).resolve())
            line = int(number)
            marks = {k for k,loc in p.sources.items() if loc == dict(file=file, line=line)}
            if not marks:
                raise ValueError("No events on that line")
            study.marks = marks
            study.index = next(i for i,e in enumerate(study.events) if address(e["ref"]) in marks)
            study.reveal()
            study.message = f"{len(marks)} events from line {line}"
