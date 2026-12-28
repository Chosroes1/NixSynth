# A Nix function supplies one waveshaper for a polyphonic voice and a bus insert.
{ lib, shape, resolution ? 65 }:
let
  glass = import ./glass.nix;
  table = lib.transfer resolution shape;
  replace = node: if node.op == "drive"
    then { inherit (node) id input; op = "curve"; } else node;
  inherit (import ./bus.nix) chain curve;
in {
  voice = { pan ? 0, wet ? 0.75 }: lib.instrument "graph" {
    inherit pan;
    pick = wet;
    attack = 0.006;
    decay = 0.22;
    release = 0.45;
    graph = glass // { nodes = map replace glass.nodes; };
    curve = table;
  };
  insert = gain: prefix: input: chain prefix input [
    { id = "shape"; apply = curve table; }
    { id = "trim"; apply = gain 0.8; }
  ];
}
