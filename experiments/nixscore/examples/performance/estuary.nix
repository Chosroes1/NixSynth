# Play through the same workbench entry point as the original production.
{ lib, swap ? false }:
let
  base = import ../estuary/production.nix { inherit lib; };
  inherit (import ../../performance-score.nix) on perform;
  catalog = import ./functions.nix;
  rule = (import ../../performance.nix).from catalog;
  target = { path = [ "lead" "home" "1" ]; pattern = "curve"; event = "land"; };
  octave = on (e: e.ref == target) (rule "lift" "octave" { semitones = 12; });
  touch = on (e: e.value.track == "lead") (rule "byPitch" "highLead" {
    threshold = 84; factor = 0.8;
  });
  steps = if swap then [ touch octave ] else [ octave touch ];
  take = perform { inherit (base) score; inherit steps; };
in base // {
  id = "estuary-performance-study";
  title = "Estuary · Upper register";
  score = take.score;
  study = { inherit base catalog target steps take; };
}
