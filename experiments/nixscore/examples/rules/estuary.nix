# This project remains directly playable by the existing project adapter.
{ lib, swap ? false }:
let
  base = import ../estuary/production.nix { inherit lib; };
  inherit (import ../../velocity-score.nix) on perform;
  catalog = import ./functions.nix;
  rule = (import ../../velocity.nix).from catalog;
  target = { path = [ "lead" "home" "1" ]; pattern = "curve"; event = "land"; };
  phrase = on (e: e.value.track == "lead") (rule "soften" "lead" { factor = 0.8; });
  accent = on (e: e.ref == target) (rule "cap" "landing" { limit = 0.45; });
  steps = if swap then [ accent phrase ] else [ phrase accent ];
  take = perform { inherit (base) score; inherit steps; };
in base // {
  id = "estuary-velocity-study";
  title = "Estuary · Velocity";
  score = take.score;
  study = { inherit base catalog target steps take; };
}
