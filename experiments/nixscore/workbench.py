"""Inspect, amend and render trusted NixScore projects. Stdout is always JSON."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

from lab import address, beat, changes, parse_shift, trace
from pluck import compare, render, write_checked
from production import INPUT_GAIN, Mixdown, project_pair, render_project
from project import Project, repair, require_clean, select, update
from rules import freeze_family, velocity_path, without_rule


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="local Nix file")
    parser.add_argument("--session", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("inspect", "check", "review", "members", "diff", "cache"):
        commands.add_parser(command)
    commands.add_parser("trace").add_argument("target")
    for command in ("render", "midi", "compare", "listen"):
        op = commands.add_parser(command)
        op.add_argument("output", type=Path)
        if command == "render":
            op.add_argument("--bus", help="Render an active node or @track of an embedded mix")
    for command in ("edit", "retarget", "drop"):
        op = commands.add_parser(command)
        op.add_argument("target", help="address from inspect, or old address from review")
        op.add_argument("--save", type=Path, required=True, help="new session file")
        if command != "drop":
            op.add_argument("--mode", choices=["exact", "follow"])
        if command == "retarget":
            op.add_argument("destination", help="explicit address, even to accept the same path")
        if command == "edit":
            group = op.add_mutually_exclusive_group()
            group.add_argument("--pitch", type=int)
            group.add_argument("--transpose", type=int)
            velocity = op.add_mutually_exclusive_group()
            velocity.add_argument("--velocity", type=float)
            velocity.add_argument("--reset-velocity", action="store_true")
            op.add_argument("--pick", type=float)
            op.add_argument("--shift", type=parse_shift)
            op.add_argument("--mute", action=argparse.BooleanOptionalAction, default=None)
    draft = commands.add_parser("scratch")
    rule = commands.add_parser("rule", help="Bind a named velocity rule to a selection")
    rule.add_argument("name")
    rule.add_argument("--mode", choices=["exact", "follow"])
    refresh = commands.add_parser("refresh", help="Preview new family members, optionally accept them")
    refresh.add_argument("name")
    refresh.add_argument("--save", type=Path)
    refresh.add_argument("--listen", type=Path, help="Compare accepted and enlarged selections")
    for action in ("order", "bypass", "enable"):
        op = commands.add_parser(action, help="Preview a group policy, optionally save it")
        op.add_argument("name")
        if action == "order":
            op.add_argument("order", choices=["rule-first", "manual-first"])
        op.add_argument("--save", type=Path)
        op.add_argument("--listen", type=Path)
    for action in ("unrule", "freeze"):
        op = commands.add_parser(action)
        op.add_argument("name")
        op.add_argument("--save", type=Path, required=True)
    for op in (draft, rule):
        scope = op.add_mutually_exclusive_group(required=True)
        scope.add_argument("--target", action="append")
        scope.add_argument("--track")
        scope.add_argument("--all", action="store_true")
        if op is rule:
            scope.add_argument("--family", metavar="TARGET", help="Follow matching pattern and event on this track")
        op.add_argument("--save", type=Path)
    code = draft.add_mutually_exclusive_group(required=True)
    code.add_argument("--expr")
    code.add_argument("--tool")
    return parser.parse_args()


def amend(args, event):
    edit = copy.deepcopy(event["edit"] or {"ref": event["ref"]})
    if not args.reset_velocity and all(value is None for value in [args.pitch, args.transpose, args.velocity, args.pick,
                                       args.shift, args.mute]):
        raise ValueError("Specify a changed field")
    fields = edit.setdefault("set", {})
    if args.pitch is not None:
        fields["pitch"] = args.pitch
        edit.pop("transpose", None)
    if args.transpose is not None:
        edit["transpose"] = args.transpose
        fields.pop("pitch", None)
    if args.pick is not None:
        fields.setdefault("params", {})["pick"] = args.pick
    if args.velocity is not None:
        fields["velocity"] = args.velocity
    if args.reset_velocity:
        fields.pop("velocity", None)
    if not fields:
        edit.pop("set")
    if args.mute is not None:
        edit["mute"] = args.mute
    if args.shift is not None:
        edit["shift"] = dict(num=args.shift.numerator, den=args.shift.denominator)
    return edit


def write_mix(study, path, mix=None):
    audio = (render_project(study["after"], study["bpm"], mix) if mix
             else render(study["after"], study["bpm"]))
    peak = float(np.max(np.abs(audio)))
    if not peak:
        raise ValueError("Silent result")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp)/"preview.wav"
        data = write_checked(stage, audio if mix else audio*(.85/peak))
        if mix:
            data.update(inputGain=INPUT_GAIN, tailFrames=mix.tail, bus=mix.output)
        path.hardlink_to(stage)
    return data


def describe(study):
    rows = []
    events = study["after"]["events"]
    for i, (check, item) in enumerate(zip(study["checks"], study["changes"], strict=True), 1):
        target = address(check["ref"])
        effective = None if check["code"] else select(events, target)["effective"]
        rows.append(dict(**check, index=i, target=target, edit=item["edit"], effective=effective,
                         destinations=[address(e["ref"]) for e in check["candidates"]]))
    return rows


def dispatch(args):
    project = Project(args.project)
    layer = project.read(args.session)
    study = project.resolve(layer)
    result = study["after"]
    events = result["events"]
    command = args.command
    status = int(bool(result["issues"]))
    memberships = result.get("memberships", {})
    pending = [name for name, group in memberships.items() if group["pending"]]
    if command == "members":
        return memberships, status
    if command == "inspect":
        return dict(title=project.title, id=project.id, bpm=project.bpm, length=result["length"],
                    velocityRules={k:v["version"] for k,v in project.velocity_rules.items()},
                    pendingFamilies=pending, **({"mix":project.mix.describe()} if project.mix else {}),
                    tracks=project.tracks, tools=project.tools, issues=result["issues"], events=[
                        dict(target=address(e["ref"]), source=project.sources.get(address(e["ref"])),
                             muted=e["muted"], **e["effective"])
                        for e in sorted(events, key=lambda e: beat(e["effective"]["at"]))]), status
    if command == "check":
        return dict(events=len(events), changes=len(layer), issues=result["issues"],
                    pendingFamilies=pending), status
    if command == "review":
        return describe(study), status
    if command == "trace":
        event = select(events, args.target)
        return dict(trace(event, events), velocityPath=velocity_path(event)), status
    if command in ("unrule", "freeze"):
        new = (freeze_family if command == "freeze" else without_rule)(layer, args.name)
        issues = project.resolve(new)["after"]["issues"]
        project.save(args.save, new)
        return dict(saved=str(args.save), issues=issues, changes=len(new)), int(bool(issues))
    if command in ("retarget", "drop", "edit"):
        if command == "edit":
            require_clean(study)
            event = select(events, args.target)
            new = update(layer, event, amend(args, event), args.mode)
            dest = args.target
        else:
            index = next((i for i,c in enumerate(layer) if address(c["edit"]["ref"]) == args.target), -1)
            dest = getattr(args, "destination", None)
            new = repair(layer, index, select(events, dest) if dest else None, getattr(args, "mode", None))
        revised = project.resolve(new)
        issues = revised["after"]["issues"]
        if any(address(issue["ref"]) == dest for issue in issues):
            return dict(saved=None, issues=issues), 1
        project.save(args.save, new)
        return dict(saved=str(args.save), issues=issues, changes=len(new)), int(bool(issues))
    if status:
        return dict(issues=result["issues"]), 1
    if command == "cache":
        from stems import StemCache, project_tracks
        cache = StemCache()
        base, names = project_tracks(study["before"])
        stems = cache.prepare(base, project.bpm, names)
        original = cache.report
        if project.mix:
            mixdown = Mixdown(project.mix)
            mixdown.update(base, project.bpm, names, stems)
            original.update(mix=mixdown.report, gain=INPUT_GAIN)
        edited, routing = project_tracks(result)
        stems = cache.prepare(edited, project.bpm, routing, partner=(base, names))
        if project.mix:
            mixdown.update(edited, project.bpm, routing, stems)
            cache.report.update(mix=mixdown.report, gain=INPUT_GAIN)
        return dict(cold=original, comparison=cache.report), 0
    if command in ("scratch", "rule", "refresh", "order", "bypass", "enable"):
        from scratch import preview, preview_policy, preview_refresh, preview_rule
        if command == "refresh":
            report, revised = preview_refresh(project, result, layer, args.name)
        elif command in ("order", "bypass", "enable"):
            action = args.order if command == "order" else command
            report, revised = preview_policy(project, result, layer, args.name, action)
        else:
            targets = args.target or {address(e["ref"]) for e in events
                                      if args.all or e["effective"]["track"] == args.track}
            if command == "rule":
                report, revised = preview_rule(project, result, layer, targets, args.name, args.mode,
                                               family=args.family)
            else:
                report, revised = preview(project, result, layer, targets, expression=args.expr, tool=args.tool)
        if getattr(args, "listen", None):
            from listen import bundle
            targets = {row["target"] for row in report["diff"]
                       if row["changes"]["velocity"][0] != row["changes"]["velocity"][1]}
            report["page"] = str(bundle(args.listen, dict(revised, before=result),
                                        targets=targets, mix=project.mix, action=report.get("action", "refresh")))
        if args.save:
            if revised is None:
                raise ValueError("No changes to save")
            project.save(args.save, revised["changes"])
            report["saved"] = str(args.save)
        return report, 0
    if command == "diff":
        return [dict(target=address(e["ref"]), changes=changes(e)) for e in events if e["edit"]], 0
    if command == "render":
        mix = project.mix
        if args.bus is not None:
            if mix is None:
                raise ValueError("--bus requires a project with an embedded mix")
            mix = mix.monitor(args.bus)
        return write_mix(study, args.output, mix), 0
    if command == "midi":
        from midi_export import write_midi
        return write_midi(study, args.output), 0
    if command == "listen":
        from listen import bundle
        return {"page": str(bundle(args.output, study, mix=project.mix))}, 0
    pair = project_pair(study, project.mix) if project.mix else None
    return compare(study, args.output, pair=pair), 0


if __name__ == "__main__":
    try:
        data, code = dispatch(parse_args())
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
        sys.exit(code)
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError, TypeError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
