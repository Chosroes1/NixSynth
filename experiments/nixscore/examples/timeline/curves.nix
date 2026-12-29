# Sketch by ChatGPT (Codex). The bell crosses the turn from slow to fast.
args:
let
  base = import ./project.nix args;
  inherit (import ../../dsp/bus.nix) linear point;
in base // {
  id = "sketch-curves";
  title = "Sketch - Curves";
  timeline = base.timeline // {
    tempos = {
      start = { position = 0; bpm = 120; };
      fall = { position.bar = 2; bpm = 120; ramp = "q"; };
      rise = { position.bar = 3; bpm = 60; ramp = "seconds"; };
      land = { position = 11; bpm = 120; };
    };
  };
  mix = { tracks, drive, gain, ... }: {
    nodes = {
      colour = drive ((linear [ (point 0 1) (point 3 1.4) (point 6 1) ]) // {
        anchor = "seconds"; interpolate = "q";
      }) tracks.bells;
      level = gain ((linear [ (point 0 0.6) (point 8 1) (point 11 0.8) ]) // {
        anchor = "q"; interpolate = "seconds";
      }) "colour";
    };
    output = "level";
  };
}
