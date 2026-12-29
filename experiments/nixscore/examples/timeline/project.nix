# Sketch by ChatGPT (Codex). One bell sustains across the slowdown.
{ lib }:
let
  song = import ../sketch.nix { inherit lib; };
  point = at: value: { at = lib.time.normalize at; inherit value; };
in {
  inherit (song) tools velocityRules;
  id = "sketch-timeline";
  title = "Sketch - Time";
  timeline = {
    meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
    tempos.start = { position = 0; bpm = 120; };
    tempos.slow = { position.bar = 3; bpm = 60; };
  };
  score = lib.mapNotes "sustain" (n:
    if n.occurrence == "b" && n.pitch == lib.pitches.E5 + 5
    then n // { duration = 3; } else n) song.score;
  mix = { tracks, gain, ... }: {
    output = "gain";
    nodes.gain = gain {
      mode = "linear";
      points = [ (point 0 1) (point 8 0.7) (point 12 1) ];
    } tracks.bells;
  };
}
