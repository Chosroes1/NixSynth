"""Bundle the default or project A/B study into a standalone local listening page."""

import argparse
import base64
import json
from pathlib import Path

from evaluate import ROOT, evaluate
from lab import address, changes
from pluck import compare
from production import project_pair
from tempo_map import clock_for


def bundle(directory, project=None, *, match_rms=False, targets=None, action=None, mix=None, before_mix=None):
    study = project if project is not None else evaluate("examples/lanterns.nix")
    pair = project_pair(study, mix, before_mix=before_mix) if mix else None
    stats = compare(study, directory, match_rms=match_rms, pair=pair)
    return write_page(directory, study, stats, project=project is not None, targets=targets, action=action)


def write_page(directory, study, stats, *, project=True, targets=None, action=None):
    """Embed an already verified A/B pair without synthesizing or normalizing it again."""
    data = dict(study=study, stats=stats, sounds=[
        base64.b64encode((directory / f"{name}.wav").read_bytes()).decode("ascii")
        for name in ("A", "B", "B-minus-A")
    ])
    template = (ROOT / "listen.html").read_text(encoding="utf-8")
    plot = "lanterns-plot.js"
    if project:
        plot = "project-plot.js"
        def marked(e):
            return address(e["ref"]) in targets if targets is not None else bool(e["edit"])
        edited = [e for e in study["after"]["events"] if marked(e)]
        data["targets"] = [address(e["ref"]) for e in edited]
        data["fields"] = sorted({k for e in edited for k in changes(e)})
        if "timeline" in study:
            clock = clock_for(study)
            data["clock"] = [[float(q), float(t), float(p)] for q,t,p in zip(
                clock.positions, clock.times, clock.periods, strict=True)]
            for row, ramp in zip(data["clock"], clock.ramps, strict=True):
                if ramp:
                    row.extend([ramp.axis, ramp.slope])
            data["signatures"] = study["timeline"]["signatures"]
            if "beforeTimeline" in study:
                data["fields"].append("timeline")
        if action == "batch":
            op = study["after"]["batch"]["operation"]
            data.update(action=action, fields=["at" if "shift" in op else "pitch"])
        elif targets is not None:
            data.update(action=action, fields=["duration" if action in ("gate-order", "swing") else "velocity"])
            if action != "refresh" and edited:
                first = edited[0]
                old = next(e for e in study["before"]["events"] if e["ref"] == first["ref"])
                key = {"pitch-order": "performancePath", "gate-order": "articulationPath",
                       "swing": "onsetPath"}.get(action, "velocityPath")
                data["paths"] = [old[key], first[key]]
        # A releasable listening bundle needs no old session or source file paths.
        data["study"] = dict(title=study["title"], tracks=study["tracks"], after=dict(
            length=study["after"]["length"], events=[
                dict(ref=e["ref"], edit=marked(e), muted=e["muted"],
                     effective={k:e["effective"][k] for k in ("track", "pitch", "at", "duration")})
                for e in study["after"]["events"]]))
    template = template.replace("/*__PLOT__*/", (ROOT / plot).read_text(encoding="utf-8"))
    encoded = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    page = template.replace("/*__DATA__*/null", encoded).encode("utf-8")
    path = directory / "listen.html"
    if path.exists() and path.is_file() and not path.is_symlink() and path.read_bytes() == page:
        return path
    with path.open("xb") as file:
        file.write(page)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(bundle(parser.parse_args().directory))
