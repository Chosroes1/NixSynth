{ lib }:
let
  peak = 0.25;
  shape = phase:
    if phase < peak then -1.0 + 2.0 * phase / peak
    else 1.0 - 2.0 * (phase - peak) / (1.0 - peak);
  cycle = builtins.genList (i: shape (i / 64.0)) 64;
in import ./solo.nix {
  inherit lib;
  voice = lib.instrument "table" {
    inherit cycle;
    pick = 0.1;
    attack = 0.002;
    decay = 0.55;
    release = 0.36;
    pan = 0;
  };
}
