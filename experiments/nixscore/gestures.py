"""Single-note timing gestures, replayed on top of the manual layer."""
from copy import deepcopy
from fractions import Fraction
import re

from evaluate import ROOT, evaluate
from lab import beat
from tempo_map import rational

NAMES = {"move": "shift", "lock": "shiftKeepOff", "gate": "setGate"}


def fraction(q):
    return dict(num=q.numerator, den=q.denominator)


def gesture(name, amount):
    if name not in NAMES.values():
        raise ValueError("Unknown timing gesture")
    return dict(name=name, amount=fraction(amount))


def validate_actions(actions):
    if not isinstance(actions, list) or not actions:
        raise ValueError("Expected timing steps")
    for action in actions:
        if (not isinstance(action, dict) or action.keys() != {"name", "amount"}
                or action["name"] not in NAMES.values() or not isinstance(action["amount"], dict)):
            raise ValueError("Invalid timing step")
        value = action["amount"]
        rational(value)
        if not -(2**63) < value["num"] < 2**63 or value["den"] >= 2**63:
            raise ValueError("Timing step outside Nix integer range")


def parse_gesture(text):
    op, _, value = text.partition("=")
    try:
        if not re.fullmatch(r"[+-]?[0-9]+(?:/[0-9]+)?", value):
            raise ValueError
        return gesture(NAMES[op], Fraction(value))
    except (ValueError, ZeroDivisionError, KeyError):
        raise ValueError("Use move=1/12, lock=-1/12 or gate=1/4") from None


def append_steps(event, actions):
    edit = deepcopy(event["edit"] or {"ref": event["ref"]})
    edit.setdefault("gestures", []).extend(actions)
    return edit


def snapshot(event, after, actions):
    """Collapse the timing steps, keeping independent pitch and velocity edits."""
    edit = deepcopy(event["edit"] or {"ref": event["ref"]})
    steps = edit.pop("gestures", []) + actions
    delta = beat(after["at"]) - beat(event["inherited"]["at"])
    if delta:
        edit["shift"] = fraction(delta)
    else:
        edit.pop("shift", None)
    # Explicitly fixed gates stay fixed even if they match the current source.
    if any(a["name"] != "shift" for a in steps):
        edit.setdefault("set", {})["duration"] = after["duration"]
    return edit


def preview(event, length, actions):
    if actions:
        validate_actions(actions)
    request = dict(ref=event["ref"], note=event["effective"], length=fraction(length), actions=actions)
    report = evaluate("gestures.nix", request, roots=[ROOT])
    if report["issues"]:
        return report, None
    return report, snapshot(event, report["output"], actions)
