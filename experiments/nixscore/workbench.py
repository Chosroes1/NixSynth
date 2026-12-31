"""Inspect, amend and render trusted NixScore projects. Stdout is always JSON."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

from expression import amend_gain
from lab import address, beat, changes, parse_shift, trace
from pluck import compare, render, write_checked
from production import INPUT_GAIN, Mixdown, project_pair, render_project
from project import Project, TimelineError, drop_step, repair, require_clean, select, update
from rules import freeze_family, velocity_path, without_rule
from selection import describe_member, select_notes


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="local Nix file")
    parser.add_argument("--session", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("inspect", "check", "review", "members", "diff", "cache"):
        op = commands.add_parser(command)
        if command in ("inspect", "check"):
            op.add_argument("--stream", action="store_true", help="Validate using streaming export limits")
    timing = commands.add_parser("timeline", help="Inspect or preview a JSON marker patch")
    timing.add_argument("--draft", help="JSON file or - for stdin")
    timing.add_argument("--repair", help="JSON choices for draft or session conflicts (file or -)")
    timing.add_argument("--cursor", type=parse_shift, default=parse_shift("0"))
    timing.add_argument("--save", type=Path)
    commands.add_parser("trace").add_argument("target")
    for name, description in (
            ("pitches", "Compare score origins, base frequencies and strict MIDI keys"),
            ("timings", "Inspect event positions, key release and voice tails in beats, seconds and frames")):
        report = commands.add_parser(name, help=description)
        report.add_argument("target", nargs="?", help="One event address (default: all events)")
        report.add_argument("--stream", action="store_true", help="Validate using streaming export limits")
        if name == "timings":
            report.add_argument("--summary", action="store_true", help="Plan track ends and full WAV length")
            report.add_argument("--bus", help="Select a bus or @track for --summary")
    notes = argparse.ArgumentParser(add_help=False)
    time = notes.add_mutually_exclusive_group()
    time.add_argument("--at", type=parse_shift, metavar="Q", help="Exact effective onset in beats")
    time.add_argument("--chord", metavar="TARGET", help="Same effective onset as this note")
    time.add_argument("--range", dest="span", type=parse_shift, nargs=2, metavar=("START", "END"),
                      help="Effective onsets in [START, END) beats")
    notes.add_argument("--track")
    notes.add_argument("--pattern")
    notes.add_argument("--occurrence")
    notes.add_argument("--identity", choices=["named", "ordinal", "slot", "beat", "unverified"])
    notes.add_argument("--family", metavar="TARGET", help="Same track, pattern and event name")
    commands.add_parser("select", parents=[notes], help="Inspect notes matching all supplied criteria")
    batch = commands.add_parser("batch", parents=[notes], help="Preview one fixed selection")
    batch.add_argument("--target", action="append", dest="targets", help="Explicit member (repeatable)")
    action = batch.add_mutually_exclusive_group(required=True)
    action.add_argument("--shift", type=parse_shift, help="Move all onsets by Q beats")
    action.add_argument("--transpose", type=int, help="Move all pitches by N semitones")
    action.add_argument("--invert", choices=["up", "down"], help="Invert a close-position chord")
    batch.add_argument("--save", type=Path)
    batch.add_argument("--listen", type=Path, help="Compare this session before and after the batch")
    commands.add_parser("batch-review", help="Inspect saved and current membership")
    commands.add_parser("unbatch", help="Remove the whole batch").add_argument("--save", type=Path, required=True)
    pitch = commands.add_parser("pitch", help="Preview a tuning anchor and/or pitch motion")
    pitch.add_argument("target")
    pitch.add_argument("assignments", nargs="+", metavar="cents=N|hz=N|degrees=N|glide=C|bend=Q:C,...|vib=HZ,C")
    pitch.add_argument("--mode", choices=["follow", "exact"])
    pitch.add_argument("--save", type=Path)
    gesture = commands.add_parser("gesture", help="Preview ordered single-note timing steps")
    gesture.add_argument("target")
    gesture.add_argument("steps", nargs="*", metavar="move=Q|lock=Q|gate=Q")
    gesture.add_argument("--save", type=Path)
    gesture.add_argument("--mode", choices=["exact", "follow"])
    storage = gesture.add_mutually_exclusive_group()
    storage.add_argument("--freeze", action="store_true", help="Collapse timing steps into manual values")
    storage.add_argument("--keep-steps", action="store_true", help="Replay the ordered steps on reload")
    for command in ("render", "midi", "compare", "listen"):
        op = commands.add_parser(command)
        op.add_argument("output", type=Path)
        if command == "midi":
            op.add_argument("--bend", action="store_true", help="Approximate pitch via channel bends (±2 st)")
        if command == "render":
            op.add_argument("--stream", action="store_true", help="Export WAV in blocks, including long projects")
            span = op.add_mutually_exclusive_group()
            for unit in ("seconds", "beats", "frames"):
                span.add_argument("--" + unit, nargs=2, metavar=("START", "STOP"),
                                  help=f"With --stream, export [START, STOP) in {unit}. STOP may be end")
            op.add_argument("--bus", help="Render an active node or @track of an embedded mix")
    for command in ("edit", "retarget", "drop", "drop-step"):
        op = commands.add_parser(command)
        op.add_argument("target", help="address from inspect, or old address from review")
        op.add_argument("--save", type=Path, required=True, help="new session file")
        if command == "drop-step":
            op.add_argument("number", type=int, help="Timing step number, starting at 1")
        if command in ("edit", "retarget"):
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
            op.add_argument("--gain-curve", metavar="X:Y,...|off|inherit")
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
    if args.gain_curve is not None:
        edit = amend_gain(edit, args.gain_curve)
    elif not args.reset_velocity and all(value is None for value in [args.pitch, args.transpose, args.velocity, args.pick,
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
        if "gestures" in edit:
            raise ValueError("Use gesture move=Q to append a move, or gesture --freeze first")
        edit["shift"] = dict(num=args.shift.numerator, den=args.shift.denominator)
    return edit


def output_mix(project, bus):
    if bus is None:
        return project.mix
    if project.mix is None:
        raise ValueError("--bus requires a project with an embedded mix")
    return project.mix.monitor(bus)


def write_mix(study, path, mix=None):
    from tempo_map import clock_for
    clock = clock_for(study)
    audio = (render_project(study["after"], clock, mix) if mix
             else render(study["after"], clock))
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
    layer = study["changes"][:-1] if "batch" in study["after"] else study["changes"]
    for i, (check, item) in enumerate(zip(study["checks"], layer, strict=True), 1):
        target = address(check["ref"])
        effective = None if check["code"] else select(events, target)["effective"]
        rows.append(dict(**check, index=i, target=target, edit=item["edit"], effective=effective,
                         destinations=[address(e["ref"]) for e in check["candidates"]]))
    if "batch" in study["after"]:
        rows.append(dict(batch=study["after"]["batch"]))
    return rows


def timeline_command(args):
    from timeline import MarkerReview, compare_time, cursor_timing, exact, markers, open_for_review
    from lab import unique_fields

    def read_json(path):
        raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        return json.loads(raw, object_pairs_hook=unique_fields)

    if args.cursor < 0 or args.draft == args.repair == "-":
        raise ValueError("Use a nonnegative cursor and at most one stdin input")
    project, layer, review = open_for_review(args.project, args.session)
    result = project.resolve(layer)["after"]
    if review and args.draft:
        raise TimelineError(review.issues)
    if args.draft:
        patch = read_json(args.draft)
        try:
            candidate = project.revise(patch)
        except TimelineError as error:
            review = MarkerReview(project, layer, patch, error.issues)
    if review:
        if not args.repair:
            return dict(issues=review.issues), 1
        candidate = review.repair(read_json(args.repair))
        layer = review.layer
    elif args.repair:
        raise ValueError("No marker conflicts to repair")
    elif not args.draft:
        if args.save:
            raise ValueError("--save requires --draft or --repair")
        return dict(**markers(project), timing=project.timing, issues=result["issues"],
                    cursor=exact(args.cursor), **cursor_timing(project.clock, args.cursor)), int(bool(result["issues"]))
    report, _, _ = compare_time(project, result, layer, candidate, args.cursor)
    if review:
        report["timing"] = candidate.timing
    if args.save and not report["issues"]:
        candidate.save(args.save, layer)
        report["saved"] = str(args.save)
    return report, int(bool(report["issues"]))


def dispatch(args):
    if args.command == "timeline":
        return timeline_command(args)
    streaming = getattr(args, "stream", False)
    if args.command == "render" and not streaming and (args.seconds or args.beats or args.frames):
        raise ValueError("Range export requires --stream")
    project, layer = Project.open_session(args.project, args.session, streaming=streaming)
    study = project.resolve(layer)
    result = study["after"]
    events = result["events"]
    command = args.command
    status = int(bool(result["issues"]))
    memberships = result.get("memberships", {})
    pending = [name for name, group in memberships.items() if group["pending"]]
    if command == "members":
        return memberships, status
    if command in ("batch-review", "unbatch"):
        if "batch" not in result:
            raise ValueError("No batch to review or remove")
        if command == "batch-review":
            return dict(**result["batch"], issues=result["issues"]), status
        restored = project.resolve(layer[:-1])
        project.save(args.save, layer[:-1])
        issues = restored["after"]["issues"]
        return dict(saved=str(args.save), issues=issues), int(bool(issues))
    if "batch" in result and command not in (
            "select", "inspect", "pitches", "timings", "check", "review", "trace", "diff", "cache",
            "midi", "render", "listen", "compare"):
        raise ValueError("Use unbatch before editing the underlying notes or rules")
    if command == "timings" and (args.summary or args.bus is not None):
        from timeline import timing_summary
        if not args.summary or args.target is not None:
            raise ValueError("Use timings --summary [--bus NAME] without an event address")
        mix = output_mix(project, args.bus)
        if status:
            return dict(issues=result["issues"]), status
        return timing_summary(project, result, mix), status
    if command in ("pitches", "timings"):
        rows = ([select(events, args.target)] if args.target is not None
                else sorted(events, key=lambda e: beat(e["effective"]["at"])))
        if command == "timings":
            from timeline import note_timings
            return note_timings(project, result, rows), status
        from tuning import pitch_report
        return dict(issues=result["issues"], events=[
            dict(target=address(e["ref"]), at=e["effective"]["at"], **pitch_report(e)) for e in rows
        ]), status
    if command in ("select", "batch"):
        filters = dict(at=args.at, chord=args.chord, span=args.span, track=args.track,
                       pattern=args.pattern, occurrence=args.occurrence, identity=args.identity, family=args.family)
        if command == "batch":
            from batch import operation, preview_batch
            if status:
                return dict(issues=result["issues"]), 1
            name = next(k for k in ("transpose", "shift", "invert") if getattr(args, k) is not None)
            revised = preview_batch(project, layer, result, operation(name, getattr(args, name)),
                                    targets=args.targets, **filters)
            after = revised["after"]
            report = dict(**after["batch"], issues=after["issues"])
            if after["issues"]:
                return report, 1
            if args.listen:
                from listen import bundle
                targets = {row["target"] for row in report["members"]}
                report["page"] = str(bundle(args.listen, dict(revised, before=result), targets=targets,
                                            action="batch", mix=project.mix, before_mix=project.mix))
            if args.save:
                project.save(args.save, revised["changes"])
                report["saved"] = str(args.save)
            return report, 0
        query, selected = select_notes(events, **filters)
        return dict(id=project.id, query=query, count=len(selected),
                    members=[describe_member(e) for e in selected],
                    issues=result["issues"], pendingFamilies=pending), status
    if command == "inspect":
        return dict(title=project.title, id=project.id, bpm=project.bpm, length=result["length"],
                    **({"timeline": project.timeline} if project.timeline else {}),
                    velocityRules={k:v["version"] for k,v in project.velocity_rules.items()},
                    pendingFamilies=pending, **({"mix":project.mix.describe()} if project.mix else {}),
                    tracks=project.tracks, tools=project.tools, issues=result["issues"], events=[
                        dict(target=address(e["ref"]), source=project.sources.get(address(e["ref"])),
                             muted=e["muted"], **e["effective"],
                             **({"playing":e["playing"]} if "playing" in e else {}))
                        for e in sorted(events, key=lambda e: beat(e["effective"]["at"]))]), status
    if command == "check":
        report = dict(events=len(events), changes=len(layer), issues=result["issues"], pendingFamilies=pending)
        if project.timing:
            report["markerChanges"] = sum(len(project.timing[k]) for k in ("meters", "tempos"))
        return report, status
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
    if command in ("retarget", "drop", "drop-step", "edit"):
        if command == "edit":
            require_clean(study)
            event = select(events, args.target)
            new = update(layer, event, amend(args, event), args.mode)
            dest = args.target
        else:
            index = next((i for i,c in enumerate(layer) if address(c["edit"]["ref"]) == args.target), -1)
            dest = getattr(args, "destination", None)
            if command == "drop-step":
                new = drop_step(layer, index, args.number)
            else:
                new = repair(layer, index, select(events, dest) if dest else None, getattr(args, "mode", None))
        revised = project.resolve(new)
        issues = revised["after"]["issues"]
        if any(address(issue["ref"]) == dest for issue in issues):
            return dict(saved=None, issues=issues), 1
        project.save(args.save, new)
        return dict(saved=str(args.save), issues=issues, changes=len(new)), int(bool(issues))
    if status:
        return dict(issues=result["issues"]), 1
    if command == "pitch":
        from pitch_motion import amend_pitch
        event = select(events, args.target)
        edit = amend_pitch(event, args.assignments)
        new = update(layer, event, edit, args.mode)
        revised = project.resolve(new)["after"]
        issues = revised["issues"]
        if args.save and not issues:
            project.save(args.save, new)
        return dict(target=args.target, issues=issues,
                    saved=str(args.save) if args.save and not issues else None,
                    event=select(revised["events"], args.target)), int(bool(issues))
    if command == "gesture":
        from gestures import append_steps, parse_gesture, preview
        event = select(events, args.target)
        existing = "gestures" in (event["edit"] or {})
        if not args.steps and not (existing and args.freeze):
            raise ValueError("Specify timing steps or use --freeze on a saved sequence")
        actions = list(map(parse_gesture, args.steps))
        report, frozen = preview(event, beat(result["length"]), actions)
        report["target"] = args.target
        if report["issues"]:
            return report, 1
        keep = args.keep_steps or (existing and not args.freeze)
        edit = append_steps(event, actions) if keep else frozen
        new = update(layer, event, edit, args.mode)
        revised = project.resolve(new)
        report["issues"] = revised["after"]["issues"]
        if report["issues"]:
            return report, 1
        report["snapshot"] = frozen
        if keep:
            report["replay"] = select(revised["after"]["events"], args.target)["gestureReport"]
        if args.save:
            if not keep and not args.freeze and any(a["name"] == "shiftKeepOff" for a in actions):
                raise ValueError("Use --keep-steps to replay locked moves or --freeze to save a fixed gate")
            project.save(args.save, new)
            report["saved"] = str(args.save)
        return report, 0
    original = project
    if project.timing and command in ("cache", "compare", "listen"):
        original = Project(project.path)
        study.update(before=original.original, beforeBpm=original.bpm, beforeTimeline=original.timeline)
    if command == "cache":
        from stems import StemCache, project_tracks
        cache = StemCache()
        base, names = project_tracks(study["before"])
        stems = cache.prepare(base, original.clock, names)
        cold = cache.report
        if project.mix:
            mixdown = Mixdown(original.mix)
            mixdown.update(base, original.clock, names, stems)
            cold.update(mix=mixdown.report, gain=INPUT_GAIN)
        edited, routing = project_tracks(result)
        stems = cache.prepare(edited, project.clock, routing, partner=(base, names, original.clock))
        if project.mix:
            mixdown.graph = project.mix
            mixdown.update(edited, project.clock, routing, stems)
            cache.report.update(mix=mixdown.report, gain=INPUT_GAIN)
        return dict(cold=cold, comparison=cache.report), 0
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
        mix = output_mix(project, args.bus)
        if streaming:
            from stream_export import export
            return export(result, project.clock, mix, args.output, seconds=args.seconds,
                          beats=args.beats, indices=args.frames), 0
        return write_mix(study, args.output, mix), 0
    if command == "midi":
        from midi_export import write_midi
        return write_midi(study, args.output, bend=args.bend), 0
    if command == "listen":
        from listen import bundle
        return {"page": str(bundle(args.output, study, mix=project.mix, before_mix=original.mix))}, 0
    pair = project_pair(study, project.mix, before_mix=original.mix) if project.mix else None
    return compare(study, args.output, pair=pair), 0


if __name__ == "__main__":
    try:
        data, code = dispatch(parse_args())
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
        sys.exit(code)
    except TimelineError as error:
        print(json.dumps(dict(issues=error.issues), ensure_ascii=False))
        sys.exit(1)
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError, TypeError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
