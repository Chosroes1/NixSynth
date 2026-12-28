args:
let
  base = import ./feedback.nix args;
  inherit (import ../../dsp/bus.nix) point linear hold;
  inherit (args) gain drive;
  # Move the first change a third of a beat beyond the section boundary.
  wet = linear [ (point 0 0.06) (point { num = 49; den = 3; } 0.15)
                 (point 32 0.35) (point 48 0.24) (point 64 0.12) ];
  colour = hold [ (point 0 1.0) (point 32 1.8) (point 48 1.25) ];
in base // {
  nodes = base.nodes // {
    colour = drive colour "send";
    return = gain wet "colour";
  };
}
