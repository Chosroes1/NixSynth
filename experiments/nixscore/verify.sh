#!/usr/bin/env bash
# Public fixtures by default. Pass --assets to include local reference MIDI.
set -euo pipefail
cd -- "$(dirname -- "$0")"
if (( $# > 1 )) || [[ $# == 1 && $1 != --assets ]]; then
    printf '%s\n' 'Usage: verify.sh [--assets]' >&2
    exit 2
fi
nix eval --json --file tests/score.nix
nix eval --json --file tests/composition.nix
nix eval --json --file tests/velocity.nix
nix eval --json --file tests/velocity-score.nix
nix eval --json --file tests/velocity-session.nix
nix eval --json --file tests/performance.nix
nix eval --json --file tests/performance-score.nix
nix eval --json --file tests/performance-session.nix
nix eval --json --file tests/articulation.nix
nix eval --json --file tests/onset.nix
nix eval --json --file tests/timeline.nix
nix eval --json --file tests/meter.nix
nix eval --json --file tests/ramps.nix --apply "x: x.result"
nix eval --json --file tests/tuning.nix
nix eval --json --file tests/pitch.nix
nix eval --json --file tests/expression.nix
python -B -m unittest discover -s tests -v
python -B -m unittest discover -s ../terminal -v
if command -v node >/dev/null; then
    work=$(mktemp -d)
    trap 'rm -f -- "$work/A.wav" "$work/B.wav" "$work/B-minus-A.wav" "$work/listen.html"; rmdir -- "$work"' EXIT
    python -B listen.py "$work"
    node tests/listen.cjs "$work"
else
    printf '%s\n' 'Node unavailable. Skipping the standalone page smoke test.' >&2
fi
if [[ ${1:-} == --assets ]]; then
    python -B midi_check.py
    python -B check_performance_midi.py
    python -B check_articulation_midi.py
fi
