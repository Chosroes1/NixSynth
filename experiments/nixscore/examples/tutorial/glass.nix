{ lib }:
let
  graph = {
    nodes = [
      { id = "base"; op = "triangle"; ratio = 1.0; }
      { id = "upper"; op = "triangle"; ratio = 2.005; }
      { id = "tone"; op = "mix"; a = "base"; b = "upper"; amount = 0.22; }
      { id = "dry"; op = "envelope"; input = "tone"; }
      { id = "edge"; op = "drive"; input = "dry"; gain = 2.4; }
      { id = "body"; op = "smooth"; input = "edge"; alpha = 0.14; }
      { id = "left"; op = "echo"; input = "body"; seconds = 0.031; feedback = 0.32; }
      { id = "right"; op = "echo"; input = "body"; seconds = 0.047; feedback = 0.32; }
    ];
    outputs = [ "dry" "left" "right" ];
  };
in import ./solo.nix {
  inherit lib;
  voice = lib.instrument "graph" {
    inherit graph;
    attack = 0.006;
    decay = 0.22;
    release = 0.45;
    pick = 0.72;
    pan = 0;
  };
}
