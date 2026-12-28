# Two uses of the same Nix function. A local voice, then one shared return.
{ lib }:
let
  sketch = import ./sketch.nix { inherit lib; };
  enamel = import ../dsp/enamel.nix {
    inherit lib;
    shape = x: 1.5 * x - 0.5 * x * x * x;
  };
  inherit (import ../dsp/bus.nix) feedback linear point;
in sketch // {
  id = "porcelain";
  title = "Porcelain";
  score = lib.mapNotes "enamel" (note: note // (enamel.voice {})) sketch.score;
  mix = { tracks, rate, bpm, sum, gain, ... }:
    let
      frames = builtins.floor (rate * 30.0 / bpm + 0.5);
      wet = enamel.insert gain "wet" "tap";
      amount = linear [ (point 0 0.05) (point 4 0.42) (point 8 0.15) ];
    in {
      nodes = wet.nodes // {
        tap = feedback { inherit frames; amount = 0.38; tail = 10 * frames; } tracks.bells;
        return = gain amount wet.output;
        master = sum [ tracks.bells "return" ];
      };
      output = "master";
    };
}
