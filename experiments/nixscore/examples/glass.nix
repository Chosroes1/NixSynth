# Same notes as Sketch. This project supplies the signal graph.
{ lib }:
let
  base = import ./sketch.nix { inherit lib; };
  voice = n: n // {
    engine = "graph";
    params = n.params // {
      graph = import ../dsp/glass.nix;
      attack = 0.006;
      decay = 0.22;
      release = 0.45;
      pick = 0.85;
    };
  };
in base // {
  id = "glass";
  title = "Glass";
  score = lib.mapNotes "glass" voice base.score;
  tools = base.tools // {
    dry = _: { params.pick = 0.005; };
    wet = _: { params.pick = 0.995; };
  };
}
