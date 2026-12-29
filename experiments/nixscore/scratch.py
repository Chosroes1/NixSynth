"""Selection queries and atomic previews shared by workbench and studio."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import tempfile

from evaluate import evaluate
from gestures import gesture
from lab import address, beat, changes
from project import amend_binding, binding, require_clean, select
from rules import editable_velocity, family_of, manual_base, matches


def fraction(value):
    if type(value) is int:
        return Fraction(value)
    if (isinstance(value, dict) and value.keys() == {"num", "den"}
            and all(type(v) is int for v in value.values()) and value["den"] > 0):
        return beat(value)
    raise ValueError("Expected integer beats or { num, den }")


def rational(q):
    return dict(num=q.numerator, den=q.denominator)


def amend(event, patch, length):
    """Translate a patch on effective values into the existing instance layer."""
    allowed = {"pitch", "velocity", "params", "at", "duration", "muted"}
    if not isinstance(patch, dict) or patch.keys() - allowed:
        raise ValueError("Expected patch with only " + ", ".join(sorted(allowed)))
    base = manual_base(event)
    edit = deepcopy(event["edit"] or {"ref": event["ref"]})
    fields = edit.setdefault("set", {})
    if "pitch" in patch:
        if edit.get("pitchEdit", {}).keys() & {"cents", "hz", "degrees"}:
            raise ValueError("Use pitch to replace a tuning anchor")
        pitch = patch["pitch"]
        if type(pitch) is not int or not 0 <= pitch <= 127:
            raise ValueError("Expected integer pitch in 0..127")
        if "pitch" in fields:
            fields["pitch"] = pitch
        elif pitch != base["pitch"]:
            edit["transpose"] = pitch - base["pitch"]
        else:
            edit.pop("transpose", None)
    if "at" in patch:
        at = fraction(patch["at"])
        if not 0 <= at < length:
            raise ValueError("Onset outside score")
        delta = at - beat(base["at"])
        if "gestures" in edit:
            move = at - beat(event["effective"]["at"])
            if move:
                edit["gestures"].append(gesture("shift", move))
        elif delta:
            edit["shift"] = rational(delta)
        else:
            edit.pop("shift", None)
    if "muted" in patch:
        if type(patch["muted"]) is not bool:
            raise ValueError("Expected a boolean for muted")
        if patch["muted"]:
            edit["mute"] = True
        else:
            edit.pop("mute", None)
    params = patch.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("Expected params attribute set")
    values = {k: patch[k] for k in ("duration", "velocity") if k in patch}
    if "duration" in values:
        duration = fraction(values.pop("duration"))
        if "gestures" in edit:
            if duration != beat(event["effective"]["duration"]):
                edit["gestures"].append(gesture("setGate", duration))
        else:
            values["duration"] = rational(duration)
    note = dict(event["effective"], velocity=editable_velocity(event))
    for source, current, target, updates in [
            (base, note, fields, values),
            (base["params"], note["params"], fields.setdefault("params", {}), params)]:
        for k, v in updates.items():
            if v is None or isinstance(v, bool):
                raise ValueError(f"Invalid {k}")
            # Keep explicit overrides that happen to match the base today.
            if k in current and current[k] == v:
                continue
            if k in source and source[k] == v:
                target.pop(k, None)
            else:
                target[k] = v
    if not fields["params"]:
        fields.pop("params")
    if not fields:
        edit.pop("set")
    return edit


def selected_events(result, targets):
    if result["issues"]:
        raise ValueError("Resolve pending changes first")
    events = [e for e in result["events"] if address(e["ref"]) in targets]
    if not events or len(events) != len(targets):
        raise ValueError("Empty, unknown or duplicate selection")
    events.sort(key=lambda e: beat(e["effective"]["at"]))
    return events


def preview_rule(project, result, layer, targets, name, mode=None, *, family=None):
    if name not in project.velocity_rules:
        raise ValueError("Unknown velocity rule · " + " ".join(project.velocity_rules))
    if any(c.get("transform", {}).get("name") == name for c in layer):
        raise ValueError(f"Rule {name} already bound · detach it before reselecting")
    spec = dict(name=name, version=project.velocity_rules[name]["version"])
    if family is not None:
        scope = family_of(select(result["events"], family), mode or "follow")
        spec["family"] = scope
        targets = {address(e["ref"]) for e in result["events"] if matches(scope, e)}
    return bind_members(project, result, layer, targets, spec, mode)


def preview_refresh(project, result, layer, name):
    if result["issues"]:
        raise ValueError("Resolve pending changes first")
    group = result.get("memberships", {}).get(name)
    if not group:
        raise ValueError(f"No dynamic rule {name}")
    targets = {row["target"] for row in group["members"] if row["state"] == "added"}
    if not targets:
        raise ValueError("No new members")
    spec = next(c["transform"] for c in layer if c.get("transform", {}).get("name") == name)
    return bind_members(project, result, layer, targets, spec, None)


def bind_members(project, result, layer, targets, spec, mode):
    events = selected_events(result, targets)
    default_mode = mode or spec.get("family", {}).get("mode", "follow")
    updated = {address(c["edit"]["ref"]): c for c in layer}
    for e in events:
        key = address(e["ref"])
        item = updated.get(key)
        if item and "transform" in item:
            raise ValueError(f"Overlapping velocity rules at {key}")
        if item and mode and mode != item["mode"]:
            raise ValueError(f"Existing binding uses {item['mode']} at {key}")
        item = item or binding(e, {}, default_mode)
        updated[key] = dict(item, transform=spec)
    revised = project.resolve(list(updated.values()))
    require_clean(revised)
    after = {address(e["ref"]): e for e in revised["after"]["events"]}
    rows = []
    for e in events:
        key = address(e["ref"])
        new = after[key]
        # Even a zero or an overridden velocity can become audible after reload.
        rows.append(dict(target=key, transform=new["transform"], mode=updated[key]["mode"],
                         changes={"velocity": [e["effective"]["velocity"], new["effective"]["velocity"]]}))
    return {"diff": rows}, revised


def preview_policy(project, result, layer, name, action):
    """Change the complete group in one reversible preview, keeping all inputs."""
    if result["issues"]:
        raise ValueError("Resolve pending changes first")
    updated = []
    targets = set()
    for item in layer:
        spec = item.get("transform", {})
        if spec.get("name") == name:
            spec = spec.copy()
            if action == "manual-first":
                spec["order"] = action
            elif action == "rule-first":
                spec.pop("order", None)
            elif action == "bypass":
                spec["bypass"] = True
            elif action == "enable":
                spec.pop("bypass", None)
            else:
                raise ValueError("Unknown rule operation")
            item = dict(item, transform=spec)
            targets.add(address(item["edit"]["ref"]))
        updated.append(item)
    if not targets:
        raise ValueError(f"No active rule {name}")
    if updated == layer:
        raise ValueError("Rule already has this setting")
    revised = project.resolve(updated)
    require_clean(revised)
    after = {address(e["ref"]): e for e in revised["after"]["events"]}
    rows = []
    for e in selected_events(result, targets):
        key = address(e["ref"])
        new = after[key]
        rows.append(dict(target=key, before=e["velocityPath"], after=new["velocityPath"],
                         changes={"velocity":[e["effective"]["velocity"], new["effective"]["velocity"]]}))
    return dict(action=action, name=name, diff=rows), revised


def preview(project, result, layer, targets, *, expression=None, tool=None):
    events = selected_events(result, targets)
    if (expression is None) == (tool is None):
        raise ValueError("Choose one expression or tool")
    if tool is not None and tool not in project.tools:
        raise ValueError("Unknown tool · " + " ".join(project.tools))
    selection = [dict(e["effective"], velocity=editable_velocity(e), effectiveVelocity=e["effective"]["velocity"],
                      ref=e["ref"], inherited=e["inherited"], origin=e["origin"],
                      steps=e["steps"], muted=e["muted"], source=project.sources.get(address(e["ref"])))
                 for e in events]
    info = dict(path=str(project.path), bpm=project.bpm, title=project.title, id=project.id,
                tracks=project.tracks, length=result["length"])
    if project.timeline:
        info.update(timeline=project.timeline)
    with tempfile.TemporaryDirectory(prefix="nixscore-draft-") as temp:
        file = Path(temp)/"draft.nix"
        if expression is not None:
            file.write_text("{ selection, selected, project, lib, apply, tools }:\n" + expression + "\n",
                            encoding="utf-8")
        value = evaluate("scratch.nix", dict(selection=selection, selected=selection[0], project=info,
                         expression=str(file), tool=tool), roots=[project.path.parent, temp])
    if not isinstance(value, dict) or value.keys() != {"_nixscorePatches"}:
        return {"value": value}, None
    patches = value["_nixscorePatches"]
    if not isinstance(patches, list) or len(patches) != len(events):
        raise ValueError("Expected one patch per selected event")
    updated = {address(c["edit"]["ref"]): c for c in layer}
    for event, patch in zip(events, patches, strict=True):
        key = address(event["ref"])
        try:
            edit = amend(event, patch, beat(result["length"]))
        except ValueError as exc:
            raise ValueError(f"{key} · {exc}") from None
        if edit == (event["edit"] or {"ref": event["ref"]}):
            continue
        prior = updated.get(key, {})
        if len(edit) == 1 and "transform" not in prior:
            updated.pop(key, None)
        else:
            updated[key] = amend_binding(prior, event, edit)
    revised = project.resolve(list(updated.values()))
    require_clean(revised)
    after = {address(e["ref"]): e for e in revised["after"]["events"]}
    diff = []
    for event in events:
        key = address(event["ref"])
        new = after[key]
        delta = changes(dict(new, inherited=event["effective"], muted=False))
        if "velocity" not in delta and editable_velocity(event) != editable_velocity(new):
            delta["inputVelocity"] = [editable_velocity(event), editable_velocity(new)]
        if event["muted"] != new["muted"]:
            delta["muted"] = [event["muted"], new["muted"]]
        if delta:
            diff.append(dict(target=key, changes=delta))
    return {"diff": diff}, revised if diff else None
