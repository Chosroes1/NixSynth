# The starting tempo follows the preceding speed.
{ lib }: import ./pace.nix {
  inherit lib;
  changes.ramps.ease = { from = 4; to = 8; bpm = 84; };
}
