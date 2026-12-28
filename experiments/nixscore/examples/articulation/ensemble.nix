# Give the fourth pulse a longer gate without changing the grid or advancing the fifth.
let
  lib = import ../../compose.nix;
  inherit (lib.time) fraction;
  inherit (import ../../articulation.nix) on perform from explain compare;
  inherit (import ../performance/ensemble.nix) target scope song;
  catalog = import ./functions.nix;
  rule = from catalog;
  phrase = layout: duration:
    let base = song layout 0.9;
    in base // {
      score = lib.mapNotes "fourth gate" (n:
        if n.identity.point.ordinal == 4 then n // { inherit duration; } else n) base.score;
    };
  base = phrase "inserted" (fraction 2 3);
  study = project: ref: limit: swap:
    let
      local = on (e: e.ref == ref);
      half = local (rule "scaleGate" "half" { factor = fraction 1 2; });
      cap = local (rule "limitGate" "cap" { inherit limit; });
      steps = if swap then [ cap half ] else [ half cap ];
    in {
      inherit steps catalog;
      base = project;
      target = ref;
      take = perform { inherit (project) score; inherit steps; };
    };
  pair = study base target (fraction 1 3);
  a = (pair false).take;
  b = (pair true).take;
in {
  inherit base phrase scope target rule catalog study pair a b;
  report = { A = explain a target; B = explain b target; inherit (compare a b) changed; };
}
