"""检查《Lanterns》的乐谱、试听差异和独立编辑层。"""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote

from evaluate import evaluate


def beat(value):
    return Fraction(value["num"], value["den"])


def address(ref):
    return "/".join(quote(k, safe="") for k in (*ref["path"], ref["pattern"], ref["event"]))


def changes(event):
    old, new = event["inherited"], event["effective"]
    result = {}
    for a, b, prefix in [(old, new, ""), (old["params"], new["params"], "params.")]:
        for k in sorted((a.keys() | b.keys()) - {"params"}):
            if a.get(k) != b.get(k):
                result[prefix + k] = [a.get(k), b.get(k)]
    if event["muted"]:
        result["mute"] = [False, True]
    return result


def display(value):
    if isinstance(value, dict) and value.keys() == {"num", "den"}:
        return str(beat(value))
    return json.dumps(value, ensure_ascii=False)


def describe(diff):
    return ", ".join(f"{k}  {display(a)} → {display(b)}" for k, (a, b) in diff.items())


def inspect(study, events):
    print(f"◆ {study['title']}   {study['bpm']} BPM   {beat(study['after']['length'])} 拍")
    print("      起点     时值    音高   力度   事件")
    for event in events:
        note = event["effective"]
        mark = "×" if event["muted"] else "*" if event["edit"] else " "
        print(f"{mark} {str(beat(note['at'])):>8} {str(beat(note['duration'])):>8}"
              f" {note['pitch']:>6} {note['velocity']:>6.2f}   {address(event['ref'])}")


def trace(event, events):
    ref = event["ref"]
    related = [e["ref"] for e in events if e["ref"]["pattern"] == ref["pattern"]
               and e["ref"]["event"] == ref["event"]]
    return dict(**event, related=related)


def print_trace(data):
    print(f"◆ {address(data['ref'])}")
    for step in data["steps"]:
        if step["op"] == "place":
            print(f"  ↳ {step['key']}   +{beat(step['offset'])} 拍")
        else:
            print(f"  ↳ {display(step)}")
    print("  参数             原型       继承值       生效值")
    values = [data[k] for k in ("origin", "inherited", "effective")]
    for fields in [values, [v["params"] for v in values]]:
        for key in sorted(set().union(*fields) - {"kind", "params"}):
            print(f"  {key:<12}" + "".join(f"{display(v.get(key)):>12}" for v in fields))
    print("  同源   " + "  ".join(address(ref) for ref in data["related"]))
    print("  局部   " + (describe(changes(data)) or "无生效差异"))


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"JSON 键重复 {key!r}")
        fields[key] = value
    return fields


def read_edits(path):
    if path is None:
        result = evaluate("examples/lanterns.nix")["after"]
        return [e["edit"] for e in result["events"] if e["edit"]]
    text = sys.stdin.read() if str(path) == "-" else path.read_text(encoding="utf-8")
    edits = json.loads(text, object_pairs_hook=unique_fields)
    if not isinstance(edits, list) or not all(isinstance(e, dict) for e in edits):
        raise ValueError("编辑层应为 JSON 对象数组")
    return edits


def load_study(path):
    if path is None:
        return evaluate("examples/lanterns.nix")
    return evaluate("session.nix", read_edits(path))


def replace_edit(args):
    # Resolve against the current source. Address strings are for selection
    # only, the serialized session always carries the structured reference.
    edits = read_edits(args.session)
    base = evaluate("session.nix", [])["before"]
    ref = next((e["ref"] for e in base["events"] if address(e["ref"]) == args.address), None)
    if ref is None:
        raise ValueError(f"未知事件 {args.address}")
    keep = [e for e in edits if e.get("ref") != ref]
    if args.command == "reset":
        if len(keep) == len(edits):
            raise ValueError("此事件没有局部修改")
        return keep
    edit = {"ref": ref}
    if args.pitch is not None:
        edit["set"] = {"pitch": args.pitch}
    if args.pick is not None:
        edit.setdefault("set", {})["params"] = {"pick": args.pick}
    if args.transpose is not None:
        edit["transpose"] = args.transpose
    if args.shift is not None:
        edit["shift"] = {"num": args.shift.numerator, "den": args.shift.denominator}
    if args.mute:
        edit["mute"] = True
    if len(edit) == 1:
        raise ValueError("请指定修改参数")
    return keep + [edit]


def parse_shift(value):
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError("请输入拍数，例如 1/3") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, help="用 JSON 文件替换示例中的局部修改")
    parser.add_argument("--json", action="store_true", help="结构化输出")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inspect", help="按起点列出事件，* 表示局部修改，× 表示静音")
    commands.add_parser("check", help="检查编辑目标和拨弦参数")
    commands.add_parser("diff", help="显示生效差异")
    commands.add_parser("edits", help="输出局部修改 JSON")
    commands.add_parser("trace", help="追溯一个事件").add_argument("address")
    commands.add_parser("render", help="导出 A、B 和差分 WAV").add_argument("directory", type=Path)
    commands.add_parser("midi", help="导出演奏 MIDI，列出无法保留的信息").add_argument("path", type=Path)
    edit = commands.add_parser("edit", help="替换一个事件的全部局部修改，输出新编辑层")
    edit.add_argument("address")
    pitch = edit.add_mutually_exclusive_group()
    pitch.add_argument("--pitch", type=int, metavar="MIDI")
    pitch.add_argument("--transpose", type=int, metavar="SEMITONES")
    edit.add_argument("--shift", type=parse_shift, metavar="BEATS")
    edit.add_argument("--pick", type=float)
    edit.add_argument("--mute", action="store_true")
    reset = commands.add_parser("reset", help="撤销指定事件的局部修改，输出新编辑层")
    reset.add_argument("address")
    for action in (edit, reset):
        action.add_argument("--save", type=Path, help="同时写到一个新文件，拒绝覆盖")
    args = parser.parse_args()
    editing = args.command in ("edit", "reset")
    if editing:
        if args.command == "edit" and args.pick is not None and not 0 < args.pick < 1:
            raise ValueError("pick 应在 0 和 1 之间")
        study = evaluate("session.nix", replace_edit(args))
    else:
        study = load_study(args.session)
    result = study["after"]
    events = sorted(result["events"], key=lambda e: beat(e["effective"]["at"]))
    command = args.command
    issues = result["issues"]
    if not issues and (editing or command in ("check", "render")):
        from pluck import plan
        try:
            plan(result, study["bpm"])
        except ValueError as error:
            issues = [{"code": "unplayable", "detail": str(error)}]
    if issues:
        if args.json or command == "check":
            print(json.dumps({"issues": issues}, ensure_ascii=False))
        else:
            print(display(issues), file=sys.stderr)
        return 1
    if command == "inspect":
        if not args.json:
            inspect(study, events)
            return 0
        out = {**result, "events": events}
    elif command == "trace":
        match = next((e for e in events if address(e["ref"]) == args.address), None)
        if not match:
            raise ValueError(f"未知事件 {args.address}")
        out = trace(match, events)
        if not args.json:
            print_trace(out)
            return 0
    elif command == "diff":
        out = [{"ref": e["ref"], "changes": diff} for e in events if (diff := changes(e))]
        if not args.json:
            for change in out:
                print(f"{address(change['ref'])}   {describe(change['changes'])}")
            return 0
    elif command == "check":
        out = dict(events=len(events), edits=sum(bool(e["edit"]) for e in events), issues=[])
    elif command == "edits" or editing:
        out = [e["edit"] for e in events if e["edit"]]
        if editing and args.save is not None:
            with args.save.open("x", encoding="utf-8") as file:
                print(json.dumps(out, indent=2, ensure_ascii=False), file=file)
    elif command == "midi":
        from midi_export import write_midi
        out = write_midi(study, args.path)
    else:
        from pluck import compare
        out = compare(study, args.directory)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
