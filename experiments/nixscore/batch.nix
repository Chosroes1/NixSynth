# Reuse the score's tuning-aware transposition on already resolved notes.
{ input }:
let
  inherit (import ./score.nix) transpose;
  apply = { note, semitones }:
    let
      score = { events = [ { value = note; steps = []; } ]; };
      value = (builtins.head (transpose semitones score).events).value;
    in builtins.intersectAttrs { pitch = null; pitchSource = null; frequencyHz = null; } value;
in map apply (builtins.fromJSON (builtins.readFile input))
