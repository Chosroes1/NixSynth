# Stage 5 baseline. Each composition still looks like one rule to the session.
{ lib, factor ? 0.8, limit ? 0.6, bypassCap ? false }:
let
  song = import ./inserted.nix { inherit lib; };
  inherit (import ../../velocity.nix) from run;
  rule = from (import ./functions.nix);
  chain = steps: {
    version = 1;
    explain = run steps;
    apply = note: (run steps note).velocity;
  };
  lighter = rule "soften" "lighter" { inherit factor; };
  ceiling = (rule "cap" "ceiling" { inherit limit; }) // { bypass = bypassCap; };
in song // {
  id = "velocity-chain";
  title = "Velocity Chain";
  velocityRules = {
    softenThenCap = chain [ lighter ceiling ];
    capThenSoften = chain [ ceiling lighter ];
  };
}
