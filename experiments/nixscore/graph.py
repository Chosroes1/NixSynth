"""Experimental vector executor for the same nodes as dsp/reference.nix."""
import math
import numpy as np


def validate_curve(curve):
    if (not isinstance(curve, list) or not 3 <= len(curve) <= 257 or len(curve) % 2 != 1
            or not all(type(x) in (int, float) and -1 <= x <= 1 for x in curve)
            or curve[len(curve)//2] != 0):
        raise ValueError("Expected an odd transfer table in [-1,1] passing through zero")


def transfer(x, curve):
    return np.interp(x, np.linspace(-1, 1, len(curve)), curve)


def validate(graph, rate):
    if (not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list)
            or not 1 <= len(graph["nodes"]) <= 32):
        raise ValueError("Expected a graph of 1–32 nodes")
    seen = set()
    for node in graph["nodes"]:
        if not isinstance(node, dict) or not isinstance(node.get("id"), str) or node["id"] in seen:
            raise ValueError("Expected a unique node id")
        op = node.get("op")
        inputs = () if op == "triangle" else ("a", "b") if op == "mix" else ("input",)
        ranges = {
            "triangle": {"ratio": (.01, 16)}, "mix": {"amount": (0, 1)}, "envelope": {}, "curve": {},
            "drive": {"gain": (.01, 64)}, "smooth": {"alpha": (.001, 1)},
            "echo": {"seconds": (1/rate, 2), "feedback": (-.95, .95)},
        }
        if not isinstance(op, str) or op not in ranges:
            raise ValueError("Unknown graph operator")
        if node.keys() != {"id", "op", *inputs, *ranges[op]}:
            raise ValueError(f"Unexpected fields for {op}")
        for key in inputs:
            if not isinstance(node[key], str) or node[key] not in seen:
                raise ValueError(f"Missing or forward input to {node['id']}")
        for key, (lo, hi) in ranges[op].items():
            if type(node[key]) not in (int, float) or not lo <= node[key] <= hi:
                raise ValueError(f"Invalid {key} for {op}")
        seen.add(node["id"])
    outputs = graph.get("outputs")
    if (not isinstance(outputs, list) or len(outputs) != 3
            or not all(isinstance(k, str) and k in seen for k in outputs)):
        raise ValueError("Expected dry, left and right outputs")


def execute(params, rate, gate, size, hz, *, cycles=None):
    """One buffer per node, one fresh feedback state per note."""
    bank = {}
    i = np.arange(size, dtype=float)
    for node in params["graph"]["nodes"]:
        op = node["op"]
        x = bank.get(node.get("input"))
        if op == "triangle":
            phase = i * (hz * node["ratio"] / rate) if cycles is None else cycles * node["ratio"]
            y = 1 - 4 * abs(phase - np.floor(phase) - .5)
        elif op == "mix":
            a = node["amount"]
            y = (1-a) * bank[node["a"]] + a * bank[node["b"]]
        elif op == "envelope":
            attack = np.minimum(1, i / max(1, rate * params["attack"]))
            decay = 1 / (1 + i / (params["decay"] * rate))
            tail = np.clip(1 - (i-gate) / (params["release"] * rate * .5), 0, 1)
            y = x * attack * decay * tail
        elif op == "curve":
            y = transfer(x, params["curve"])
        elif op == "drive":
            v = x * node["gain"]
            y = v / (1 + abs(v))
        elif op == "smooth":
            alpha = node["alpha"]
            y = np.empty_like(x)
            last = 0.
            for j, value in enumerate(x):
                last = y[j] = alpha * value + (1-alpha) * last
        elif op == "echo":
            delay = math.floor(node["seconds"] * rate + .5)
            y = x.copy()
            for j in range(delay, size, delay):
                count = min(delay, size-j)
                y[j:j+count] += node["feedback"] * y[j-delay:j-delay+count]
        else:
            raise ValueError(f"Unknown operator {op}")
        bank[node["id"]] = y
    return np.stack([bank[k] for k in params["graph"]["outputs"]])
