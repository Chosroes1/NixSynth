args:
let
  base = import ./mix.nix args;
  inherit (import ../../dsp/bus.nix) feedback;
  inherit (base.nodes.send) frames;
in base // {
  nodes = base.nodes // {
    send = feedback { inherit frames; amount = 0.35; tail = 12 * frames; } "melody";
  };
}
