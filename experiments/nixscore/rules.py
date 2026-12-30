"""Fixed and track-local family selections. Each name owns one group."""
from collections import defaultdict

from lab import address


def valid_spec(spec):
    return (isinstance(spec, dict) and spec.keys() - {"family", "order", "bypass"} == {"name", "version"}
            and ("family" not in spec or valid_family(spec["family"]))
            and ("order" not in spec or spec["order"] == "manual-first")
            and ("bypass" not in spec or spec["bypass"] is True)
            and isinstance(spec["name"], str) and spec["name"].isprintable()
            and bool(spec["name"]) and not any(c.isspace() for c in spec["name"])
            and type(spec["version"]) is int and spec["version"] > 0)


def valid_family(scope):
    return (isinstance(scope, dict) and scope.keys() == {"track", "pattern", "event", "mode"}
            and scope["mode"] in ("follow", "exact")
            and all(isinstance(scope[k], str) and scope[k] for k in ("track", "pattern", "event")))


def family_of(event, mode=None):
    ref = event["ref"]
    scope = dict(track=event["inherited"]["track"], pattern=ref["pattern"], event=ref["event"])
    if mode is not None:
        scope["mode"] = mode
    return scope


def matches(scope, event):
    ref = event["ref"]
    return (scope["track"] == event["inherited"]["track"]
            and scope["pattern"] == ref["pattern"] and scope["event"] == ref["event"])


def freeze_family(changes, name):
    """Stop proposing additions. Retain member evidence, rule and overrides."""
    frozen = []
    for item in changes:
        spec = item.get("transform", {})
        if spec.get("name") == name and "family" in spec:
            item = dict(item, transform={k:v for k,v in spec.items() if k != "family"})
        frozen.append(item)
    if frozen == changes:
        raise ValueError(f"No dynamic rule {name}")
    return frozen


def columns(raw, events):
    keys = [address(e["ref"]) for e in events]
    result = {}
    for name, column in raw.items():
        if not valid_spec(dict(name=name, version=column["version"])):
            raise ValueError("Expected a rule name and positive integer version")
        result[name] = dict(version=column["version"],
                            values=dict(zip(keys, column["values"], strict=True)))
    return result


def without_rule(changes, name):
    """Detach a whole group, preserving independent manual edits."""
    remaining = []
    found = False
    for item in changes:
        if item.get("transform", {}).get("name") != name:
            remaining.append(item)
            continue
        found = True
        if item["edit"].keys() != {"ref"}:
            remaining.append({k: v for k, v in item.items() if k != "transform"})
    if not found:
        raise ValueError(f"No active rule {name}")
    return remaining


def rule_value(column, version, key):
    if column is None:
        return None, "missing-velocity-rule"
    if column["version"] != version:
        return None, "changed-velocity-rule"
    value = column["values"][key]
    return value, "invalid-rule-velocity" if value is None else None


def manual_first(info):
    return info.get("order") == "manual-first"


def velocity_path(event):
    """Ordered, auditable steps for both the terminal and JSON clients."""
    info = event.get("transform")
    manual = (event["edit"] or {}).get("set", {}).get("velocity")
    path = [dict(step="inherited", value=event["inherited"]["velocity"])]
    hand = dict(step="manual", value=manual)
    if info:
        if manual_first(info) and manual is not None:
            path.append(hand)
        bypass = info["state"] == "bypassed"
        path.append(dict(step="bypass" if bypass else "rule", name=info["name"],
                         value=info["velocity"]))
    if manual is not None and not (info and manual_first(info)):
        path.append(hand)
    return path


def apply_rules(rules, changes, result):
    """Review every member before publishing any rule output to the score."""
    after = result["after"]
    events = {address(e["ref"]): e for e in after["events"]}
    groups = defaultdict(list)
    for item, check in zip(changes, result["checks"], strict=True):
        if "transform" not in item:
            continue
        spec = item["transform"]
        column = rules.get(spec["name"])
        key = address(check["ref"])
        info = dict(spec, currentVersion=column and column["version"], state="blocked")
        check["transform"] = info
        groups[spec["name"]].append(check)
        if check["code"]:
            continue
        value, code = rule_value(column, spec["version"], key)
        if spec.get("bypass") and code in (None, "invalid-rule-velocity"):
            note = events[key]["effective" if manual_first(spec) else "inherited"]
            value, code = note["velocity"], None
        if "family" in spec and not matches(spec["family"], events[key]):
            code = "outside-family"
        if code is None:
            info["velocity"] = value
            continue
        check["code"] = code
        after["issues"].append(dict(ref=check["ref"], code=code, name=spec["name"]))

    for group in groups.values():
        if any(check["code"] for check in group):
            continue
        for check in group:
            event = events[address(check["ref"])]
            info = check["transform"]
            event["transform"] = info
            if info.get("bypass"):
                info["state"] = "bypassed"
            elif not manual_first(info) and "velocity" in event["edit"].get("set", {}):
                info["state"] = "overridden"
            else:
                info["state"] = "active"
                event["effective"] = dict(event["effective"], velocity=info["velocity"])
            event["velocityPath"] = velocity_path(event)

    previous = {address(c["ref"]): c for c in result["checks"]}
    for name, group in groups.items():
        spec = group[0]["transform"]
        if "family" in spec:
            after.setdefault("memberships", {})[name] = membership(
                spec, group, events, rules.get(name), previous)


def membership(spec, group, events, column, previous):
    """A matching address never supersedes the review of its old identity."""
    scope = spec["family"]
    current = {key: e for key, e in events.items() if matches(scope, e)}
    rows = []
    bound = set()
    for check in group:
        key = address(check["ref"])
        bound.add(key)
        e = events.get(key)
        state = "conflict" if check["code"] else "kept"
        if key not in current:
            state = "removed"
        rows.append(dict(target=key, state=state, code=check["code"], mode=check["mode"],
                         old=check["basis"]["inherited"]["velocity"],
                         inherited=e["inherited"]["velocity"] if e else None,
                         computed=check["transform"].get("velocity"),
                         effective=e["effective"]["velocity"] if e else None))
    for key, e in current.items():
        if key in bound:
            continue
        prior = previous.get(key, {})
        value, code = rule_value(column, spec["version"], key)
        if "transform" in prior:
            code = "overlapping-rule"
        code = prior.get("code") or code
        override = (e["edit"] or {}).get("set", {}).get("velocity")
        if spec.get("bypass"):
            value = e["effective" if manual_first(spec) else "inherited"]["velocity"]
            if code == "invalid-rule-velocity":
                code = None
        proposed = override if override is not None and not manual_first(spec) else value
        rows.append(dict(target=key, state="added", code=code, mode=prior.get("mode", scope["mode"]), old=None,
                         inherited=e["inherited"]["velocity"], computed=value,
                         effective=e["effective"]["velocity"],
                         proposed=None if code else proposed))
    return dict(family=scope, members=rows, pending=any(row["state"] != "kept" for row in rows))


def manual_base(event):
    """Backspace on a manual exception should reveal the rule underneath."""
    if "transform" in event and not manual_first(event["transform"]):
        return dict(event["inherited"], velocity=event["transform"]["velocity"])
    return event["inherited"]


def editable_velocity(event):
    if manual_first(event.get("transform", {})):
        return event["edit"].get("set", {}).get("velocity", event["inherited"]["velocity"])
    return event["effective"]["velocity"]
