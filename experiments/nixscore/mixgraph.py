"""Stereo routing with local delay state for the block playback experiment."""
from pathlib import Path

import numpy as np

from evaluate import evaluate
from graph import transfer, validate_curve
from pluck import RATE, beats, frame
from tempo_map import TempoMap


def load_mix(path, tracks, bpm):
    spec = evaluate("mix.nix", dict(path=str(Path(path).resolve(strict=True)),
                                    tracks=tracks, bpm=bpm, rate=RATE))
    return MixGraph(spec, tracks, bpm)


def merge(intervals, stop):
    merged = []
    for a, b in sorted(intervals):
        b = min(b, stop)
        if a >= b:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(b, merged[-1][1])
        else:
            merged.append((a, b))
    return merged


class Delay:
    """A wet-only tap. Read past samples before overwriting them."""
    def __init__(self, frames, feedback=0):
        self.feedback = np.float32(feedback)
        self.history = np.zeros((frames, 2), dtype=np.float32)
        self.cursor = 0

    def process(self, source):
        delay = len(self.history)
        wet = np.empty_like(source)
        if not self.feedback and len(source) >= delay:
            split = delay-self.cursor
            wet[:split] = self.history[self.cursor:]
            wet[split:delay] = self.history[:self.cursor]
            wet[delay:] = source[:-delay]
            self.history[:] = source[-delay:]
            self.cursor = 0
            return wet
        offset = 0
        while offset < len(source):
            count = min(len(source)-offset, delay-self.cursor)
            past = self.history[self.cursor:self.cursor+count]
            wet[offset:offset+count] = past
            # One write per frame. Later wraps in this same block must see it.
            if self.feedback:
                past[:] = source[offset:offset+count] + self.feedback * past
            else:
                past[:] = source[offset:offset+count]
            self.cursor = (self.cursor+count) % delay
            offset += count
        return wet


class Automation:
    """Anchor each knot, then interpolate between the resolved absolute frames."""
    def __init__(self, name, lane, bpm):
        points = lane.get("points")
        valid_clock = isinstance(bpm, TempoMap) or (type(bpm) is int and bpm > 0)
        axes = ("q", "seconds")
        anchor = lane.get("anchor", "q")
        interpolate = lane.get("interpolate", "seconds")
        if (not valid_clock or set(lane) - {"mode", "points", "anchor", "interpolate"}
                or anchor not in axes or interpolate not in axes
                or lane.get("mode") not in ("linear","hold") or not isinstance(points,list)
                or not 1 <= len(points) <= 4096):
            raise ValueError(f"Invalid automation at {name}")
        self.mode = lane["mode"]
        frames, values = [], []
        for i, point in enumerate(points):
            error = f"Invalid automation point {i+1} at {name}"
            if (not isinstance(point, dict) or set(point) - {"at", "value", "anchor"}
                    or not {"at", "value"} <= point.keys() or point.get("anchor", anchor) not in axes):
                raise ValueError(error)
            at, value = point["at"], point["value"]
            if (not isinstance(at,dict) or set(at) != {"num","den"}
                    or any(type(v) is not int for v in at.values())
                    or at["num"] < 0 or at["den"] <= 0
                    or type(value) not in (int,float) or not 0 <= value <= 16):
                raise ValueError(error)
            pos = (frame(beats(at), bpm) if point.get("anchor", anchor) == "q"
                   else round(beats(at) * RATE))
            if pos > 2**53 or (frames and pos <= frames[-1]):
                raise ValueError(error + ": expected distinct increasing frames")
            frames.append(pos)
            values.append(value)
        self.frames = np.array(frames, dtype=np.int64)
        self.values = np.array(values, dtype=np.float64)
        # Constant BPM makes both domains affine in frame number. Keep the
        # legacy interpolation for that case, and for all unannotated lanes.
        self.clock = (bpm if self.mode == "linear" and interpolate == "q"
                      and isinstance(bpm, TempoMap) and len(set(bpm.periods)) > 1 else None)
        if self.clock:
            self.knots = self.clock.positions_at_frames(self.frames, RATE)
            if np.any(np.diff(self.knots) <= 0):
                raise ValueError(f"Indistinguishable automation positions at {name}")

    def samples(self, start, count):
        positions = np.arange(start, start+count)
        if self.mode == "hold":
            index = np.searchsorted(self.frames, positions, side="right")-1
            values = self.values[np.maximum(0,index)]
        elif self.clock:
            q = self.clock.positions_at_frames(positions, RATE)
            values = np.interp(q, self.knots, self.values)
        else:
            values = np.interp(positions, self.frames, self.values)
        return values.astype(np.float32)[:,None]


def inputs(name, node):
    if not isinstance(node, dict):
        raise ValueError(f"Expected an operator at {name}")
    op = node.get("op")
    if op == "sum":
        sources = node.get("inputs")
        if (set(node) != {"op", "inputs"} or not isinstance(sources, list)
                or not 1 <= len(sources) <= 64):
            raise ValueError(f"Expected 1–64 inputs at {name}")
        return sources
    if op in ("gain", "drive"):
        value = node.get("amount")
        if (set(node) != {"op", "input", "amount"} or
                not (isinstance(value,dict) or type(value) in (float,int) and 0 <= value <= 16)):
            raise ValueError(f"Expected amount in [0, 16] at {name}")
    elif op == "curve":
        if set(node) != {"op", "input", "curve"}:
            raise ValueError(f"Invalid transfer node at {name}")
        validate_curve(node["curve"])
    elif op == "delay":
        value = node.get("frames")
        fields = {"op", "input", "frames"}
        if "feedback" in node:
            fields.update(("feedback", "tail"))
            k, tail = node["feedback"], node.get("tail")
            if (type(k) not in (int, float) or not 0 < abs(k) <= .95
                    or type(tail) is not int or type(value) is not int or not value <= tail <= 4*RATE):
                raise ValueError(f"Invalid feedback or tail at {name}")
        if set(node) != fields or type(value) is not int or not 1 <= value <= 4*RATE:
            raise ValueError(f"Expected 1–{4*RATE} delay frames at {name}")
    else:
        raise ValueError(f"Unknown mix operator at {name}")
    return [node["input"]]


class MixGraph:
    """Names beginning with @ refer to tracks. Only reachable nodes run."""
    def __init__(self, spec, tracks, bpm=None):
        if (not isinstance(spec, dict) or set(spec) != {"nodes", "output"}
                or not isinstance(spec["nodes"], dict) or len(spec["nodes"]) > 64):
            raise ValueError("Expected a mix with output and up to 64 nodes")
        nodes = spec["nodes"]
        self.output = spec["output"]
        order = {}
        sources = set()
        depth = {}
        stack = []
        for name in nodes:
            if not isinstance(name, str) or not name or name.startswith("@"):
                raise ValueError(f"Invalid mix node name {name!r}")

        def visit(key):
            if not isinstance(key, str):
                raise ValueError(f"Invalid mix input at {stack[-1] if stack else 'output'}")
            if key in depth:
                return depth[key]
            if key.startswith("@") and key[1:] in tracks:
                sources.add(key[1:])
                return 0
            if key not in nodes:
                raise ValueError(f"Unknown mix input {key!r} at {stack[-1] if stack else 'output'}")
            if key in stack:
                raise ValueError("Mix cycle: " + " -> ".join(stack + [key]))
            stack.append(key)
            node = nodes[key]
            upstream = max(visit(src) for src in inputs(key, node))
            stack.pop()
            depth[key] = upstream + node.get("tail", node.get("frames", 0))
            if depth[key] > 4*RATE:
                raise ValueError(f"Mix path exceeds 4 seconds of delay at {key}")
            order[key] = node
            return depth[key]

        self.tail = visit(self.output)
        self.nodes, self.tracks = order.copy(), sources.copy()
        # Diagnose broken bypassed branches too, but allocate no history for them.
        for name in nodes:
            visit(name)
        self.lanes = {}
        self.bpm = bpm
        for key, node in nodes.items():
            if isinstance(node.get("amount"),dict):
                lane = Automation(key, node["amount"], bpm)
                if key in self.nodes:
                    self.lanes[key] = lane
        self.recurrent = any("feedback" in n for n in self.nodes.values())
        self.unused = sorted(set(nodes) - self.nodes.keys())

    def monitor(self, key):
        """Select a live bus or input with its own upstream delay budget."""
        if key not in self.nodes and not (key.startswith("@") and key[1:] in self.tracks):
            raise ValueError(f"Unknown active mix source {key!r}")
        return MixGraph(dict(nodes=self.nodes, output=key), self.tracks, self.bpm)

    def describe(self):
        return dict(output=self.output, nodes=self.nodes, order=list(self.nodes),
                    tracks=sorted(self.tracks), unused=self.unused, tailFrames=self.tail,
                    feedback=self.recurrent,
                    automationFrames={k:v.frames.tolist() for k,v in self.lanes.items()})

    def history(self):
        return {name: Delay(n["frames"], n.get("feedback", 0)) for name, n in self.nodes.items() if n["op"] == "delay"}

    def process(self, tracks, count, history=None, *, start=0):
        """Without history, shift whole arrays directly for an offline reference."""
        bank = {"@"+k: v for k, v in tracks.items()}
        silence = np.zeros((count, 2), np.float32)
        for track in self.tracks:
            bank.setdefault("@"+track, silence)
        with np.errstate(over="raise", invalid="raise"):
            for name, node in self.nodes.items():
                op = node["op"]
                if op == "sum":
                    out = np.zeros_like(silence)
                    for key in node["inputs"]:
                        out += bank[key]
                elif op == "curve":
                    out = transfer(bank[node["input"]], node["curve"]).astype(np.float32)
                elif op == "delay":
                    x = bank[node["input"]]
                    if history is None:
                        d = node["frames"]
                        out = np.zeros_like(x)
                        out[d:] = x[:-d]
                        if "feedback" in node:
                            k = np.float32(node["feedback"])
                            for i in range(2*d, count, d):
                                size = min(d, count-i)
                                out[i:i+size] += k * out[i-d:i-d+size]
                    else:
                        out = history[name].process(x)
                else:
                    amount = (self.lanes[name].samples(start, count) if name in self.lanes
                              else np.float32(node["amount"]))
                    out = bank[node["input"]] * amount
                    if op == "drive":
                        out /= 1 + np.abs(out)
                bank[name] = out
        return bank[self.output]

    def from_stems(self, mix, gain, start=0, stop=None):
        """Rebuild a window with leading history from unscaled cached tracks."""
        if stop is None:
            stop = mix.frames + self.tail
        if not 0 <= start <= stop <= mix.frames+self.tail:
            raise ValueError("Invalid cached mix interval")
        left = 0 if self.recurrent else max(0, start-self.tail)
        tracks = {}
        for name in self.tracks:
            part = mix.stems[name].samples[left:stop]
            buf = np.zeros((stop-left, 2), np.float32)
            buf[:len(part)] = part * gain
            tracks[name] = buf
        return self.process(tracks, stop-left, start=left)[start-left:]

    def affected(self, changes, stop):
        """Propagate changed windows once per bus, merging at each fan-in."""
        windows = {"@"+name: [span] for name, span in changes.items()}
        for name, node in self.nodes.items():
            delta = node.get("frames", 0)
            windows[name] = merge(((a+delta, stop if "feedback" in node else b+delta) for src in inputs(name, node)
                                   for a, b in windows.get(src, ())), stop)
        return merge(windows.get(self.output, ()), stop)
