# The starting tempo is fixed here. The ramp ends at the next point.
{ lib }: import ./pace.nix {
  inherit lib;
  changes.tempos = {
    ease-start = { position = 4; bpm = 120; ramp = "q"; };
    ease = { position = 8; bpm = 84; };
  };
}
