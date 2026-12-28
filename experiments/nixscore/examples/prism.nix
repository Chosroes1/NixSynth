# Write a transfer function here or replace it from the selection console.
{ lib }:
let
  base = import ./glass.nix { inherit lib; };
  soft = x: let y = 2.8 * x; in y / (1.0 + (if y < 0 then -y else y));
  fold = x: 3.0 * x - 4.0 * x * x * x;
  change = node: if node.op == "drive"
    then { inherit (node) id input; op = "curve"; }
    else node;
  voice = n: n // {
    params = n.params // {
      graph = n.params.graph // { nodes = map change n.params.graph.nodes; };
      curve = lib.transfer 65 soft;
    };
  };
in base // {
  id = "prism";
  title = "Prism";
  score = lib.mapNotes "prism" voice base.score;
  tools = base.tools // {
    fold = _: { params.curve = lib.transfer 65 fold; };
    linear = _: { params.curve = lib.transfer 9 (x: x); };
  };
}
