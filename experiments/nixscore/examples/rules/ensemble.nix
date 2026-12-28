# The author can use arbitrary Nix predicates. Only the second step is local.
let
  lib = import ../../compose.nix;
  inherit (import ../../velocity-score.nix) on family perform compare;
  catalog = import ./functions.nix;
  rule = (import ../../velocity.nix).from catalog;
  song = layout: velocity: import ./phrase.nix { inherit lib layout velocity; };
  old = song "original" 0.8;
  new = song "inserted" 0.9;
  scope = { track = "keys"; pattern = "pulses"; event = "hit-4"; };
  fourth = family scope;
  pair = e: fourth e && builtins.elem e.value.occurrence [ "first" "last" ];
  ending = e: fourth e && e.value.occurrence == "last";
  lighter = on pair (rule "soften" "lighter" { factor = 0.8; });
  ceiling = on ending (rule "cap" "ceiling" { limit = 0.6; });
  hand = on ending (rule "manual" "exception" { value = 0.5; });
  play = project: steps: perform { inherit (project) score; inherit steps; };
  steps = [ lighter ceiling ];
  takes = {
    original = play old steps;
    fixed = play new steps;
    dynamic = play new [ (on fourth lighter) ceiling ];
    swapped = play new [ ceiling lighter ];
    manualFirst = play new ([ hand ] ++ steps);
    manualLast = play new (steps ++ [ hand ]);
  };
  summary = take: map (e: {
    inherit (e) ref velocityPath;
    inherit (e.effective) velocity;
  }) (builtins.filter (e: e.ref.event == scope.event) take.after.events);
in {
  inherit old new song catalog scope fourth lighter ceiling hand steps play takes summary;
  comparisons = {
    order = compare takes.fixed takes.swapped;
    manual = compare takes.manualFirst takes.manualLast;
    # Both variants end with the same manual override.
    masked = compare takes.manualLast (play new [ ceiling lighter hand ]);
  };
  report = builtins.mapAttrs (_: take: map (e: e.velocity) (summary take)) takes;
}
