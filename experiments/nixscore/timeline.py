"""Display and edit resolved project markers. Nix owns composition and validation."""
from fractions import Fraction
from itertools import accumulate

from lab import address, beat
from pluck import bounds
from project import Project, TimelineError, validate_layer
from tempo_map import TempoMap, rational


def exact(x):
    return x.numerator if x.denominator == 1 else dict(num=x.numerator, den=x.denominator)


def markers(project):
    return project.timeline or dict(
        signatures=[dict(id="start", bar=1, numerator=4, denominator=4, groups=[1]*4, at=0)],
        speeds=[dict(id="start", position=0, at=0, bpm=project.bpm)])


def seconds(clock, q):
    return clock.seconds(q) if isinstance(clock, TempoMap) else q * 60 / clock


def position(clock, sec):
    return clock.position(sec) if isinstance(clock, TempoMap) else sec * clock / 60


def bar_start(rows, bar):
    if bar < 1:
        raise ValueError("Bars start at 1")
    row = next(r for r in reversed(rows) if r["bar"] <= bar)
    return rational(row["at"]) + (bar-row["bar"]) * Fraction(4*row["numerator"], row["denominator"])


def locate(rows, q):
    row = next(r for r in reversed(rows) if rational(r["at"]) <= q)
    unit = Fraction(4, row["denominator"])
    extra, offset = divmod(q-rational(row["at"]), row["numerator"]*unit)
    group = next(i for i, end in enumerate(accumulate(row["groups"]), 1) if offset < end*unit)
    return row, row["bar"]+extra, group


def coordinate(rows, q):
    """Keep the exact offset when changing a fixed point to a group binding."""
    row, bar, group = locate(rows, q)
    start = bar_start(rows, bar) + Fraction(4*sum(row["groups"][:group-1]), row["denominator"])
    return dict(bar=bar, beat=group, offset=exact(q-start))


def parse_position(rows, words):
    if len(words) == 2 and words[0] == "q":
        q = Fraction(words[1])
        return exact(q), q
    if (len(words) not in (2, 4, 6) or words[0] != "bar"
            or len(words) >= 4 and words[2] != "beat"
            or len(words) == 6 and words[4] != "offset"):
        raise ValueError("Expected q Q or bar N [beat B [offset Q]]")
    bar = int(words[1])
    q = bar_start(rows, bar)
    pos = dict(bar=bar)
    if len(words) >= 4:
        row = next(r for r in reversed(rows) if r["bar"] <= bar)
        group = pos["beat"] = int(words[3])
        offset = Fraction(words[5]) if len(words) == 6 else Fraction(0)
        if len(words) == 6:
            pos["offset"] = exact(offset)
        unit = Fraction(4, row["denominator"])
        # An invalid address must never select an unrelated existing marker.
        if not 1 <= group <= len(row["groups"]) or not 0 <= offset < unit*row["groups"][group-1]:
            return pos, None
        q += unit*sum(row["groups"][:group-1])
        q += offset
    return pos, q


def parse_patch(project, op, arg):
    """Use a marker name to move it, otherwise replace at the resolved position."""
    table = markers(project)
    words = arg.split()
    kind = {"meter": "meters", "tempo": "tempos"}[op]
    rows = table["signatures" if op == "meter" else "speeds"]
    if len(words) == 2 and words[0] == "drop":
        if not any(r["id"] == words[1] for r in rows):
            raise ValueError("Unknown marker")
        return {kind: {words[1]: None}}
    name = None
    if len(words) >= 3 and words[-2] == "as":
        name = words[-1]
        words = words[:-2]
    if op == "tempo":
        if len(words) == 1:
            # Preserve the opening marker's coordinate when only changing BPM.
            pos = rows[0]["position"]
            q = Fraction(0)
        elif len(words) >= 4 and words[1] == "at":
            pos, q = parse_position(table["signatures"], words[2:])
        else:
            raise ValueError(":tempo BPM [at bar N|at q Q] [as NAME]")
        value = dict(position=pos, bpm=exact(Fraction(words[0])))
    else:
        if len(words) not in (4, 5) or words[-3:-1] != ["at", "bar"]:
            raise ValueError(":meter N/D [2+2+3] at bar N [as NAME]")
        n, d = map(int, words[0].split("/"))
        if len(words) == 4 and n > 256:
            raise ValueError("Specify explicit beat groups for large meters")
        groups = [int(x) for x in words[1].split("+")] if len(words) == 5 else [1]*n
        if sum(groups) != n:
            raise ValueError("Beat groups must sum to the numerator")
        bar = int(words[-1])
        q = bar_start(rows, bar)
        value = dict(bar=bar, denominator=d, groups=groups)
    if name is None:
        name = next((r["id"] for r in rows if rational(r["at"]) == q), None)
        if name is None:
            ids = {r["id"] for r in rows}
            name = next(f"{op}{i}" for i in range(1, len(ids)+2) if f"{op}{i}" not in ids)
    return {kind: {name: value}}


def describe_marker(r):
    if r is None:
        return "–"
    if "groups" in r:
        groups = "+".join(map(str, r["groups"]))
        return f'bar {r["bar"]} · {r["numerator"]}/{r["denominator"]} ({groups}) · q={rational(r["at"])}'
    pos = r["position"]
    binding = "fixed"
    if isinstance(pos, dict) and "bar" in pos:
        binding = f'bar {pos["bar"]}.{pos.get("beat", 1)} +{rational(pos.get("offset", 0))}'
    return f'{rational(r["bpm"])} BPM · {binding} · q={rational(r["at"])}'


def preview(project, current, layer, patch, cursor):
    candidate = project.revise(patch)
    return compare_time(project, current, layer, candidate, cursor)


def compare_time(project, current, layer, candidate, cursor):
    revised = candidate.resolve(layer)
    after = revised["after"]
    before_table, after_table = markers(project), markers(candidate)
    changes = []
    for kind in ("signatures", "speeds"):
        old, new = ({r["id"]: r for r in table[kind]} for table in (before_table, after_table))
        for key in sorted(old.keys() | new.keys()):
            a, b = old.get(key), new.get(key)
            # Tempo periods are derived; the legacy single BPM has no period field.
            if a and b and dict(a, tempo=None) == dict(b, tempo=None):
                continue
            changes.append(dict(kind=kind, id=key, old=a, new=b))

    def notes(result, clock):
        return {address(e["ref"]): (e["effective"], e["muted"], bounds(e["effective"], clock))
                for e in result["events"]}

    a, b = notes(current, project.clock), notes(after, candidate.clock)
    affected = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))

    def timing(clock, result):
        return dict(cursorSeconds=exact(seconds(clock, cursor)),
                    scoreSeconds=exact(seconds(clock, beat(result["length"]))))

    report = dict(markers=changes, affected=affected, cursor=exact(cursor),
                  before=timing(project.clock, current), after=timing(candidate.clock, after),
                  issues=after["issues"])
    return report, candidate, revised


class MarkerReview:
    """A failed draft and its explicit alternatives. No decisions enter a session."""

    def __init__(self, base, layer, patch, issues, *, reload=False, previous=None):
        self.base, self.layer, self.patch = base, layer, patch
        self.reload = reload
        self.issues = []
        old = markers(previous or base)["speeds"] if previous or not reload else []
        for issue in issues:
            name = issue.get("id")
            options = {}
            if issue["code"] in ("missing-beat", "outside-beat"):
                row = next((r for r in old if r["id"] == name), None)
                if row:
                    options["fixed"] = dict(position=exact(rational(row["at"])), at=row["at"])
                options.update(group=issue["group"], next=issue["next"])
                issue = {k:v for k,v in issue.items() if k not in ("group", "next")}
            elif issue["code"] == "changed-marker":
                kind = issue["kind"]
                table = markers(base)["speeds" if kind == "tempos" else "signatures"]
                options.update(discard=issue["current"], reapply=issue["after"])
                for row in table:
                    target = row["id"]
                    if target not in patch[kind]:
                        options["target " + target] = {k:v for k,v in row.items()
                                                        if k not in ("id", "at", "tempo", "numerator")}
            self.issues.append(dict(issue, options=options))

    def repair(self, choices):
        if not isinstance(choices, dict) or not choices or any(
                k not in ("tempos", "meters") or not isinstance(v, dict) or not v for k,v in choices.items()):
            raise ValueError("Expected choices by marker type and name")
        pending = {(k, name) for k, values in choices.items() for name in values}
        patch = {k:dict(v) for k,v in self.patch.items()}
        for issue in self.issues:
            kind, name = issue.get("kind"), issue.get("id")
            if (kind, name) not in pending:
                raise TimelineError(self.issues)
            pending.remove((kind, name))
            choice = choices[kind][name]
            if not isinstance(choice, str) or choice not in issue["options"]:
                raise ValueError(f"Unknown repair for {kind}.{name}")
            edits = patch.setdefault(kind, {})
            if choice == "discard":
                del edits[name]
            elif choice.startswith("target "):
                target = choice[7:]
                if target in edits:
                    raise ValueError("Destination already has a marker edit")
                edits[target] = edits.pop(name)
            elif choice != "reapply":
                edits[name] = dict(position=issue["options"][choice]["position"], bpm=issue["bpm"])
        if pending:
            raise ValueError("Repair refers to a marker without a conflict")
        return self.base.revise(patch)


def review_reload(path, timing, layer, previous=None):
    """Validate the old evidence against the very source used for the new draft."""
    base = Project(path)
    validate_layer(layer)
    if previous and previous.id != base.id:
        raise ValueError("Project id changed")
    try:
        Project(path, timing=timing, previous=base.snapshot)
    except TimelineError as error:
        patch = {kind:{name:item["after"] for name,item in timing[kind].items()}
                 for kind in ("meters", "tempos")}
        return MarkerReview(base, layer, patch, error.issues, reload=True, previous=previous)
    raise ValueError("Source changed during review. Reload the project")


def open_for_review(path, session):
    if session is None:
        return Project(path), [], None
    data, timing = Project.session_data(session)
    try:
        project = Project(path, timing=timing)
    except TimelineError:
        if timing is None:
            raise
        review = review_reload(path, timing, data["changes"])
        if data["project"] != review.base.id:
            raise ValueError("Session belongs to another project")
        return review.base, [], review
    return project, project._read(data), None
