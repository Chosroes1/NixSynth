"""Read-only selections over one resolved project snapshot."""
from fractions import Fraction

from expression import exact
from lab import address, beat
from project import select
from rules import family_of, matches


def identity_of(note):
    # Same fallback as review.nix. Preserve generator coordinates when present.
    return note.get("identity", {"rule": "named" if "occurrence" in note else "unverified"})


def select_notes(events, *, at=None, chord=None, span=None, track=None, pattern=None,
                 occurrence=None, identity=None, family=None, targets=None):
    """Return resolved criteria and the matching events for use with this snapshot only."""
    if sum(v is not None for v in (at, chord, span)) > 1:
        raise ValueError("Choose one of --at, --chord or --range")
    query = {k: v for k, v in dict(track=track, pattern=pattern, occurrence=occurrence,
                                  identity=identity, chord=chord).items() if v is not None}
    if chord is not None:
        at = beat(select(events, chord)["effective"]["at"])
    if at is not None:
        if type(at) not in (int, Fraction) or at < 0:
            raise ValueError("Expected a nonnegative rational onset")
        query["at"] = exact(at)
    if span is not None:
        start, end = span
        if not all(type(q) in (int, Fraction) for q in (start, end)) or not 0 <= start < end:
            raise ValueError("Expected 0 <= start < end in beats")
        query["range"] = dict(start=exact(start), end=exact(end))
    if family is not None:
        scope = family_of(select(events, family))
        query["family"] = dict(target=family, **scope)
    if targets is not None:
        marked = set(targets)
        if not marked or len(marked) != len(targets):
            raise ValueError("Expected distinct marked addresses")
        query["targets"] = sorted(marked)
    if not query:
        raise ValueError("Specify at least one selection criterion")

    def includes(event):
        note = event["inherited"]
        onset = beat(event["effective"]["at"])
        return ((at is None or onset == at)
                and (span is None or start <= onset < end)
                and (track is None or note["track"] == track)
                and (pattern is None or event["ref"]["pattern"] == pattern)
                and (occurrence is None or note.get("occurrence") == occurrence)
                and (identity is None or identity_of(note)["rule"] == identity)
                and (family is None or matches(scope, event))
                and (targets is None or address(event["ref"]) in marked))

    selected = sorted(filter(includes, events),
                      key=lambda e: (beat(e["effective"]["at"]), address(e["ref"])))
    return query, selected


def describe_member(event):
    note, source = event["effective"], event["inherited"]
    return dict(target=address(event["ref"]), ref=event["ref"], track=source["track"],
                occurrence=source.get("occurrence"), identity=identity_of(source),
                inheritedAt=source["at"], at=note["at"], duration=note["duration"],
                pitch=note["pitch"], muted=event["muted"])
