# The MIDI adapter requires integer microseconds per quarter and preserves
# source order for simultaneous changes.
changes: import ./clock.nix (map (change:
  assert builtins.isInt change.tempo;
  change
) changes)
