"""Evaluate a local Nix experiment, exchanging data only as JSON."""

import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def evaluate(module, payload=None, *, roots=()):
    with tempfile.TemporaryDirectory(prefix="nixscore-") as work:
        env = os.environ.copy()
        command = ["nix", "eval", "--json", "--file", str(ROOT / module)]
        if roots:
            command.extend(["--offline", "--restrict-eval", "--no-allow-import-from-derivation"])
            env = {k: env[k] for k in ("HOME", "PATH", "USER", "LANG") if k in env}
            env["NIX_PATH"] = ""
            for path in (ROOT, work, *roots):
                command.extend(["-I", str(path)])
        if payload is not None:
            source = Path(work) / "input.json"
            source.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False), encoding="utf-8")
            env["NIXSCORE_INPUT"] = str(source)
            if roots:
                command.extend(["-I", f"request={source}", "--apply", "f: f { input = <request>; }"])
            else:
                command.extend(["--apply", 'f: f { input = builtins.getEnv "NIXSCORE_INPUT"; }'])
        try:
            output = subprocess.run(command, capture_output=True, env=env, timeout=5 if roots else None)
        except subprocess.TimeoutExpired:
            raise ValueError("Nix query timed out after 5 s") from None
        if output.returncode:
            error = output.stderr.decode(errors="replace").strip()
            raise ValueError(error or f"Nix exited {output.returncode}")
        return json.loads(output.stdout)
