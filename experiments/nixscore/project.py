"""One experimental adapter shared by the terminal and the JSON command line."""
from pathlib import Path
import json
import re

from lab import address, beat, evaluate, unique_fields
from expression import validate_gain
from gestures import validate_actions
from pitch_motion import validate_edit
from pluck import OfflineDurationError, plan, RATE, STREAM_EVENTS
from mixgraph import MixGraph
from tempo_map import TempoMap
from rules import apply_rules, columns, matches, valid_spec

TIMED_FORMAT = "nixscore-timeline-1"
GESTURE_FORMAT = "nixscore-gesture-study-1"
PITCH_FORMAT = "nixscore-pitch-study-1"
TOUCH_FORMAT = "nixscore-touch-study-1"
BATCH_FORMAT = "nixscore-batch-study-1"
STUDIES = (GESTURE_FORMAT, PITCH_FORMAT, TOUCH_FORMAT, BATCH_FORMAT)
FORMAT = "nixscore-review-1"
RULE_FORMAT = "nixscore-rules-1"
FAMILY_FORMAT = "nixscore-rules-2"
ORDER_FORMAT = "nixscore-rules-3"


def session_format(changes):
    if changes and "batch" in changes[-1]:
        return BATCH_FORMAT
    if any("gainCurve" in c["edit"] for c in changes):
        return TOUCH_FORMAT
    if any("pitchEdit" in c["edit"] for c in changes):
        return PITCH_FORMAT
    if any("gestures" in c["edit"] for c in changes):
        return GESTURE_FORMAT
    if any({"order", "bypass"} & c.get("transform", {}).keys() for c in changes):
        return ORDER_FORMAT
    if any("family" in c.get("transform", {}) for c in changes):
        return FAMILY_FORMAT
    return RULE_FORMAT if any("transform" in c for c in changes) else FORMAT


def select(events, target):
    for event in events:
        if address(event["ref"]) == target:
            return event
    raise ValueError(f"Unknown address: {target}")


def binding(event, edit, mode="follow"):
    ref = event["ref"]
    basis = {"ref": ref, "inherited": event["inherited"]}
    return dict(edit={**edit, "ref": ref}, basis=basis, mode=mode)


def amend_binding(old, event, edit, mode=None):
    """Preserve the group's selection evidence while tweaking an exception."""
    mode = mode or old.get("mode", "follow")
    if "transform" in old and mode == old["mode"]:
        return dict(old, edit=edit)
    return {**old, **binding(event, edit, mode)}


def update(changes, event, edit, mode=None):
    """Replace this target only. Dropping the last field restores inheritance."""
    ref = event["ref"]
    for i, old in enumerate(changes):
        if old["edit"]["ref"] == ref:
            if edit.keys() == {"ref"} and "transform" not in old:
                return changes[:i] + changes[i+1:]
            item = amend_binding(old, event, edit, mode)
            return changes[:i] + [item] + changes[i+1:]
    if edit.keys() == {"ref"}:
        return changes
    return changes + [binding(event, edit, mode or "follow")]


def repair(changes, index, event=None, mode=None):
    """Return a new layer. Never replace an edit already on a destination."""
    if not 0 <= index < len(changes):
        raise ValueError("No such change")
    old = changes[index]
    if event is None:
        return changes[:index] + changes[index+1:]
    if any(c["edit"]["ref"] == event["ref"] for j, c in enumerate(changes) if j != index):
        raise ValueError("Destination already has an edit")
    new = {**old, **binding(event, old["edit"], mode or old["mode"])}
    return changes[:index] + [new] + changes[index+1:]


def drop_step(changes, index, number):
    """Remove one numbered gesture, preserving the saved binding and other fields."""
    if not 0 <= index < len(changes):
        raise ValueError("No such change")
    old = changes[index]
    edit = old["edit"].copy()
    steps = edit.pop("gestures", [])
    if not 1 <= number <= len(steps):
        raise ValueError("No such timing step")
    if len(steps) > 1:
        edit["gestures"] = steps[:number-1] + steps[number:]
    if edit.keys() == {"ref"} and "transform" not in old:
        return repair(changes, index)
    return changes[:index] + [dict(old, edit=edit)] + changes[index+1:]


def require_clean(study):
    if study["after"]["issues"]:
        raise ValueError(study["after"]["issues"])


def validate_layer(changes):
    if not isinstance(changes, list):
        raise ValueError("Expected a list of changes")
    if changes and isinstance(changes[-1], dict) and changes[-1].keys() == {"batch"}:
        from batch import validate_batch
        validate_batch(changes[-1]["batch"])
        changes = changes[:-1]
    seen = set()
    specs = {}
    for i, change in enumerate(changes, 1):
        try:
            if set(change) - {"transform"} != {"basis", "edit", "mode"} or change["mode"] not in ("follow", "exact"):
                raise ValueError
            if "transform" in change:
                spec = change["transform"]
                if not valid_spec(spec) or specs.setdefault(spec["name"], spec) != spec:
                    raise ValueError
            ref = change["edit"]["ref"]
            if set(ref) != {"path", "event", "pattern"} or not isinstance(ref["path"], list):
                raise ValueError
            if not all(isinstance(k, str) and k for k in [*ref["path"], ref["pattern"], ref["event"]]):
                raise ValueError
            basis = change["basis"]
            if basis["ref"] != ref or not isinstance(basis["inherited"], dict):
                raise ValueError
            old = basis["inherited"]
            if not {"pitch", "at", "duration", "track", "velocity"} <= old.keys():
                raise ValueError
            scope = change.get("transform", {}).get("family")
            if scope and not matches(scope, basis):
                raise ValueError
            if (type(old["pitch"]) not in (int, float) or not 0 <= old["pitch"] <= 127
                    or type(old["velocity"]) not in (int, float) or not 0 <= old["velocity"] <= 1
                    or beat(old["at"]) < 0 or beat(old["duration"]) <= 0):
                raise ValueError
            if not isinstance(change["edit"].get("set", {}), dict):
                raise ValueError
            if "gainCurve" in change["edit"]:
                validate_gain(change["edit"]["gainCurve"])
            if "pitchEdit" in change["edit"]:
                validate_edit(change["edit"]["pitchEdit"])
            if "gestures" in change["edit"]:
                validate_actions(change["edit"]["gestures"])
            if address(ref) in seen:
                raise ValueError
            seen.add(address(ref))
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            raise ValueError(f"Invalid or duplicate change #{i}") from None


class TimelineError(ValueError):
    def __init__(self, issues):
        self.issues = issues
        super().__init__(json.dumps(issues, ensure_ascii=False))


class Project:
    """Freeze the Nix source until an explicit reload. Layers carry no executable paths."""

    def __init__(self, path, *, timing=None, patch=None, previous=None, streaming=False):
        self.streaming = streaming
        self.path = Path(path).resolve(strict=True)
        request = dict(path=str(self.path), rate=RATE)
        if streaming:
            request.update(maxEvents=STREAM_EVENTS)
        if timing is not None:
            request.update(timing=timing)
        if patch is not None:
            request.update(patch=patch)
        if previous is not None:
            request.update(previous=previous)
        raw = evaluate("open.nix", request)
        if raw.get("issues"):
            raise TimelineError(raw["issues"])
        self.timeline = raw.get("timeline")
        self.timing = raw.get("timing")
        self.title, self.bpm, self.id = raw["title"], raw["bpm"], raw["id"]
        if not all(isinstance(v, str) and v and v.isprintable() for v in [self.title, self.id]):
            raise ValueError("Expected printable project id and title")
        if self.timeline:
            self.clock = TempoMap(self.timeline["speeds"])
        elif type(self.bpm) is not int or self.bpm <= 0:
            raise ValueError("Expected positive integer BPM")
        else:
            self.clock = self.bpm
        self.tools = raw["tools"]
        self.sources = {}
        self.score = raw["score"]
        self.snapshot = raw["snapshot"]
        self._manual_values = {}
        self.velocity_rules = columns(raw["velocityRules"], self.score["events"])
        self.tracks = []
        seen = set()
        for e in self.score["events"]:
            key = address(e["ref"])
            if key in seen:
                raise ValueError(f"Duplicate address: {key}")
            seen.add(key)
            pos = e.pop("source", None)
            if isinstance(pos, dict) and isinstance(pos.get("file"), str):
                file = Path(pos["file"]).resolve()
                if (file.is_relative_to(self.path.parent) and file.suffix == ".nix"
                        and file.is_file() and type(pos.get("line")) is int and pos["line"] > 0):
                    self.sources[key] = dict(file=str(file), line=pos["line"])
            note = e["value"]
            if note.get("kind") != "note":
                raise ValueError(f"Expected note at {key}")
            track = note["track"]
            if not isinstance(track, str) or not track.isprintable() or not track.strip():
                raise ValueError(f"Invalid track at {key}")
            if "occurrence" in note and not (isinstance(note["occurrence"], str) and note["occurrence"]):
                raise ValueError(f"Invalid occurrence at {key}")
            if "identity" in note and (not isinstance(note["identity"], dict)
                                       or note["identity"].get("rule") not in ("named","ordinal","slot","beat")):
                raise ValueError(f"Unknown identity rule at {key}")
            if track not in self.tracks:
                self.tracks.append(track)
        self.mix = MixGraph(raw["mix"], self.tracks, self.clock) if "mix" in raw else None
        self.original = self.resolve([])["after"]

    @property
    def stem(self):
        return re.sub(r"[^A-Za-z0-9_-]", "-", self.title)[:48] or "study"

    def revise(self, patch):
        if not isinstance(patch, dict) or not patch:
            raise ValueError("Expected a nonempty timeline patch")
        return Project(self.path, timing=self.timing, patch=patch, previous=self.snapshot,
                       streaming=self.streaming)

    @staticmethod
    def session_data(path):
        data = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        timing = None
        if isinstance(data, dict) and data.get("format") in (TIMED_FORMAT, *STUDIES):
            validate_layer(data.get("changes"))
            expected = session_format(data["changes"])
            if data["format"] != (expected if expected in STUDIES else TIMED_FORMAT):
                raise ValueError("Edit fields and session format disagree")
            if expected in STUDIES and set(data) == {"format", "project", "changes"}:
                return data, None
            if set(data) != {"format", "project", "changes", "timing"} or not isinstance(data["timing"], dict):
                raise ValueError("Invalid timeline session")
            timing = data["timing"]
        return data, timing

    @classmethod
    def open_session(cls, project, path, *, streaming=False):
        if path is None:
            return cls(project, streaming=streaming), []
        data, timing = cls.session_data(path)
        instance = cls(project, timing=timing, streaming=streaming)
        return instance, instance._read(data)

    def read(self, path):
        if path is None:
            return []
        return self._read(self.session_data(path)[0])

    def _read(self, data):
        formats = (FORMAT, RULE_FORMAT, FAMILY_FORMAT, ORDER_FORMAT, TIMED_FORMAT, *STUDIES)
        if not isinstance(data, dict) or data.get("format") not in formats:
            raise ValueError("Expected a review session with selection evidence")
        if data.get("project") != self.id:
            raise ValueError("Session belongs to another project")
        validate_layer(data.get("changes"))
        if data["format"] == TIMED_FORMAT or (data["format"] in STUDIES and "timing" in data):
            if not self.timing or data.get("timing") != self.timing:
                raise ValueError("Open this session with its timeline")
        elif data["format"] != session_format(data["changes"]):
            raise ValueError("Rule data and session format disagree")
        return data["changes"]

    def save(self, path, changes):
        validate_layer(changes)
        data = dict(format=session_format(changes), project=self.id, changes=changes)
        if self.timing:
            data["timing"] = self.timing
            if data["format"] not in STUDIES:
                data["format"] = TIMED_FORMAT
        encoded = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
        with Path(path).open("x", encoding="utf-8") as target:
            target.write(encoded + "\n")

    def rule_columns(self, changes, result):
        """Evaluate only new manual inputs, in one Nix call per edit."""
        specs = {}
        for item in changes:
            spec = item.get("transform", {})
            if spec.get("order") == "manual-first" and not spec.get("bypass"):
                specs[spec["name"]] = spec
        if not specs:
            return self.velocity_rules
        requests = {}
        owners = {address(c["edit"]["ref"]): c.get("transform", {}).get("name") for c in changes}
        for i, event in enumerate(result["after"]["events"]):
            velocity = (event["edit"] or {}).get("set", {}).get("velocity")
            if velocity is None:
                continue
            key = address(event["ref"])
            for name, spec in specs.items():
                if self.velocity_rules.get(name, {}).get("version") != spec["version"]:
                    continue
                if owners[key] == name or ("family" in spec and matches(spec["family"], event)):
                    requests[name, i, velocity] = key
        missing = [k for k in requests if k not in self._manual_values]
        if missing:
            inputs = [dict(name=name, index=i, velocity=v) for name, i, v in missing]
            values = evaluate("open.nix", dict(path=str(self.path), rate=RATE, snapshot=self.snapshot, inputs=inputs,
                                              **({"timing": self.timing} if self.timing else {})),
                              roots=[self.path.parent])
            self._manual_values.update(zip(missing, values, strict=True))
        rules = self.velocity_rules.copy()
        for request, key in requests.items():
            name = request[0]
            if rules[name] is self.velocity_rules[name]:
                rules[name] = dict(rules[name], values=rules[name]["values"].copy())
            rules[name]["values"][key] = self._manual_values[request]
        return rules

    def validate_voices(self, result, *, annotate=True):
        plan(result, self.clock, annotate=annotate, streaming=self.streaming)

    def resolve(self, changes):
        validate_layer(changes)
        if changes and "batch" in changes[-1]:
            from batch import resolve_batch
            return resolve_batch(self, changes)
        meta = dict(title=self.title, bpm=self.bpm, tracks=self.tracks)
        if self.timeline:
            meta.update(timeline=self.timeline)
        if not changes and hasattr(self, "original"):
            return dict(**meta, changes=[],
                        before=self.original, after=self.original, checks=[])
        result = evaluate("apply.nix", dict(score=self.score, changes=changes))
        after = result["after"]
        # A rejected change stays in the layer, never in the auditioned notes.
        # Validate the underlying sound even if a target is awaiting review.
        try:
            self.validate_voices({**after, "issues": []})
        except ValueError as error:
            if not changes:
                raise
            # A valid relative edit can become unplayable after the source
            # changes (e.g. transpose +1 inherited 126, now inherits 127).
            # Keep the new base visible so the old edit can be repaired.
            # A tempo change can push an edited voice past the offline limit
            # with identical inherited notes. The unedited project passed above.
            check_duration = isinstance(error, OfflineDurationError)
            evidence = {address(c["edit"]["ref"]): c["basis"]["inherited"] for c in changes}
            for e in after["events"]:
                if e["edit"] and (check_duration or evidence[address(e["ref"])] != e["inherited"]):
                    try:
                        self.validate_voices(dict(after, issues=[], events=[e]), annotate=False)
                    except ValueError as exc:
                        after["issues"].append(dict(ref=e["ref"], code="unplayable-edit", detail=str(exc)))
                        e.update(edit=None, effective=e["inherited"], muted=False)
            self.validate_voices({**after, "issues": []})
        errors = {address(issue["ref"]): issue for issue in after["issues"]}
        reports = {address(e["ref"]): e["gestureReport"] for e in after["events"] if "gestureReport" in e}
        for check in result["checks"]:
            key = address(check["ref"])
            issue = errors.get(key, {})
            check["code"] = issue.get("code")
            if "detail" in issue:
                check["detail"] = issue["detail"]
            if key in reports:
                check["gestureReport"] = reports[key]
        if any("transform" in c for c in changes):
            apply_rules(self.rule_columns(changes, result), changes, result)
            # A rule may silence an intervening attack and change a legato link.
            if any("playing" in e for e in after["events"]):
                self.validate_voices({**after, "issues": []})
        return dict(**meta, changes=changes,
                    before=getattr(self, "original", after), **result)
