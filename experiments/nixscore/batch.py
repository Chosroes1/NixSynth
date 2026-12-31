"""One fixed group above the ordinary session. Never select from its own output."""
from fractions import Fraction

from evaluate import evaluate
from expression import exact
from lab import address, beat
from selection import describe_member, select_notes
from tempo_map import rational
from tuning import frequency, tuned


def operation(name, value):
    if name == "shift" and type(value) in (Fraction, int) and value:
        return {"shift": exact(value)}
    if name == "transpose" and type(value) is int and 0 < abs(value) <= 127:
        return {"transpose": value}
    if name == "invert" and value in ("up", "down"):
        return {"invert": value}
    raise ValueError("Expected shift Q, transpose N (nonzero), or invert up|down")


def criteria(query):
    """Decode the resolved 17.1 query. Re-resolve anchors to detect drift."""
    options = {k: query[k] for k in ("track", "occurrence", "pattern", "identity", "chord") if k in query}
    if "at" in query and "chord" not in query:
        options["at"] = rational(query["at"])
    if "range" in query:
        options["span"] = tuple(rational(query["range"][k]) for k in ("start", "end"))
    if "family" in query:
        options["family"] = query["family"]["target"]
    if "targets" in query:
        options["targets"] = query["targets"]
    return options


def evidence(event):
    # Include the prototype and generation path even if a manual edit masks a change.
    return {k: event[k] for k in ("ref", "origin", "steps", "inherited", "effective", "muted")}


def differences(saved, current):
    fields = {}
    for name, old in saved.items():
        new = current[name]
        if old == new:
            continue
        if isinstance(old, dict) and isinstance(new, dict):
            for key in sorted(old.keys() | new.keys()):
                if key not in old or key not in new or old[key] != new[key]:
                    fields[f"{name}.{key}"] = [old.get(key), new.get(key)]
        else:
            fields[name] = [old, new]
    return fields


def validate_batch(spec):
    try:
        if set(spec) != {"operation", "query", "members"} or not spec["members"]:
            raise ValueError
        (name, value), = spec["operation"].items()
        if operation(name, rational(value) if name == "shift" else value) != spec["operation"]:
            raise ValueError
        options = criteria(spec["query"])
        if not options or not isinstance(spec["members"], list):
            raise ValueError
        seen = set()
        for row in spec["members"]:
            ref = row["ref"]
            if (evidence(row) != row or not isinstance(ref["path"], list)
                    or not all(isinstance(v, str) and v for v in [*ref["path"], ref["pattern"], ref["event"]])
                    or address(ref) in seen):
                raise ValueError
            describe_member(row)
            seen.add(address(ref))
        if "targets" in options and (not isinstance(options["targets"], list)
                                      or set(options["targets"]) != seen):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("Invalid batch evidence or operation") from None


def preview_batch(project, layer, result, action, **options):
    if result["issues"] or "batch" in result:
        raise ValueError("Resolve conflicts or remove the existing batch first")
    query, selected = select_notes(result["events"], **options)
    if not selected or ("targets" in query and len(selected) != len(query["targets"])):
        raise ValueError("Empty selection or missing marked notes")
    spec = dict(query=query, operation=action, members=list(map(evidence, selected)))
    return project.resolve(layer + [{"batch": spec}])


def review(spec, result):
    query = spec["query"]
    events = result["events"]
    current = {address(e["ref"]): e for e in events}
    try:
        resolved, selected = select_notes(events, **criteria(query))
    except ValueError as error:
        resolved, selected = None, []
        anchor_error = str(error)
    matches = {address(e["ref"]) for e in selected}
    rows = []
    for saved in spec["members"]:
        key = address(saved["ref"])
        event = current.get(key)
        row = dict(target=key, saved=describe_member(saved), state="kept")
        if event is None:
            row["state"] = "missing"
        else:
            row["current"] = describe_member(event)
            changed = differences(saved, evidence(event))
            if changed:
                row.update(state="changed", changed=changed)
                if row["saved"]["occurrence"] != row["current"]["occurrence"]:
                    row["state"] = "reused-path"
                elif row["saved"]["identity"] != row["current"]["identity"]:
                    row["state"] = "changed-identity"
            if key not in matches:
                row["outside"] = True
                if not changed:
                    row["state"] = "outside"
        rows.append(row)
    added = sorted(matches - {r["target"] for r in rows})
    report = dict(query=query, operation=spec["operation"], members=rows, added=added, applied=False)
    if resolved != query:
        report["currentQuery"] = resolved
        if resolved is None:
            report["anchorError"] = anchor_error
    if result["issues"]:
        report["reason"] = "upstream-conflict"
    elif added or resolved != query or any(row["state"] != "kept" for row in rows):
        report["reason"] = "selection-changed"
    return report


def transform(action, selected, length):
    notes = [e["effective"] for e in selected]
    if "shift" in action:
        delta = rational(action["shift"])
        starts = [beat(n["at"]) + delta for n in notes]
        for e, q in zip(selected, starts, strict=True):
            if not 0 <= q < length:
                raise ValueError(f'Onset outside score at {address(e["ref"])}: {q}')
        return [dict(at=exact(q)) for q in starts]

    if "invert" in action:
        # A tuned pitch can project just above or below the same numeric key.
        # Compare exact sounding anchors, without rounding away microtones.
        hz = [frequency(n) for n in notes]
        low, high = min(hz), max(hz)
        # Check both representations at the octave: even two ordinary keys
        # exactly 12 apart may evaluate to a frequency ratio just below 2.
        keys = [n["pitch"] for n in notes]
        if (len({beat(n["at"]) for n in notes}) != 1
                or not low < high < 2 * low or max(keys) - min(keys) >= 12):
            raise ValueError("Invert requires simultaneous pitches spanning more than 0 and less than 12 semitones")
        edge, delta = (low, 12) if action["invert"] == "up" else (high, -12)
        intervals = [delta if f == edge else 0 for f in hz]
    else:
        intervals = [action["transpose"]] * len(notes)
    request = []
    for e, n, delta in zip(selected, notes, intervals, strict=True):
        # Tuned transposition goes through tuning.resolve, including its
        # endpoint checks. Adding to the projected key can reject a valid 127.
        if not tuned(n) and not 0 <= n["pitch"] + delta <= 127:
            raise ValueError(f'Pitch outside 0..127 at {address(e["ref"])}')
        if delta:
            request.append(dict(note=n, semitones=delta))
    values = iter(evaluate("batch.nix", request))
    patches = [next(values) if delta else {} for delta in intervals]
    for event, patch in zip(selected, patches, strict=True):
        if patch is None:
            raise ValueError(f'Pitch outside 0..127 at {address(event["ref"])}')
    return patches


def resolve_batch(project, changes):
    spec = changes[-1]["batch"]
    base = project.resolve(changes[:-1])
    result = base["after"]
    report = review(spec, result)
    after = dict(result, batch=report)
    if "reason" not in report:
        # plan annotates neighbors too. Keep all candidate events private until validation succeeds.
        events = [dict(e) for e in result["events"]]
        by_key = {address(e["ref"]): e for e in events}
        selected = [by_key[r["target"]] for r in report["members"]]
        try:
            patches = transform(spec["operation"], selected, beat(result["length"]))
            for event, patch in zip(selected, patches, strict=True):
                event["effective"] = dict(event["effective"], **patch)
                event["batch"] = spec["operation"]
                if not event["edit"]:
                    event["edit"] = dict(ref=event["ref"])
            candidate = dict(after, events=events)
            project.validate_voices(candidate)
        except (ValueError, OverflowError) as error:
            report.update(reason="invalid-batch", detail=str(error))
        else:
            after = candidate
            report["applied"] = True
            for row, event in zip(report["members"], selected, strict=True):
                row["output"] = describe_member(event)
            report["neighbors"] = [address(e["ref"]) for old, e in zip(result["events"], events, strict=True)
                                   if "batch" not in e and old.get("playing") != e.get("playing")]
    if not report["applied"]:
        after["issues"] = result["issues"] + [dict(code="batch-blocked", reason=report["reason"])]
    return dict(base, after=after, changes=changes)
