{ lib, swap ? false }:
let
  base = import ../estuary/production.nix { inherit lib; };
  target = { path = [ "lead" "home" "1" ]; pattern = "curve"; event = "land"; };
  study = (import ./ensemble.nix).study base target (lib.time.fraction 1 2) swap;
in base // {
  id = "estuary-articulation";
  title = "Estuary · Shorter gates";
  score = study.take.score;
  inherit study;
}
