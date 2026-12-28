# A proportional gate follows the revised phrase. A local exception stays fixed.
let
  inherit (import ../../time.nix) fraction less;
  inherit (import ../../articulation.nix) session on explain;
  inherit (session) save reopen watch refresh retarget;
  inherit (import ./ensemble.nix) base phrase target rule catalog scope;
  old = phrase "original" (fraction 1 3);
  half = watch scope (rule "scaleGate" "half" { factor = fraction 1 2; });
  local = on (e: e.ref == target);
  manual = local (rule "setGate" "manual" { value = fraction 1 4; });
  # A downstream step reads the new duration, not the original one.
  functions = catalog // {
    accentShort = {
      version = 1;
      valid = p: p == {};
      apply = _: n: if less n.duration (fraction 1 2) then { velocity = 1; } else {};
    };
  };
  accent = local ((import ../../articulation.nix).from functions "accentShort" "accent" {});
  store = steps: builtins.fromJSON (save { project = old; catalog = functions; inherit steps; });
  saved = store [ half accent manual ];
  args = { project = base; catalog = functions; session = saved; };
  load = project: data: reopen (args // { inherit project; session = data; });
  variant = layout: phrase layout (fraction 2 3);
  reused = variant "reused";
  intro = target // { path = [ "keys" "intro" "c" ]; };
  bridge = target // { path = [ "keys" "bridge" "c" ]; };
  repaired = retarget reused saved "half" intro bridge;
  takes = {
    original = load old saved;
    pending = load base saved;
    accepted = load base (refresh args "half");
    blocked = load reused saved;
    recovered = load reused repaired;
  };
in {
  inherit old half manual accent store saved args load variant intro bridge takes;
  report = builtins.mapAttrs (_: take: {
    inherit (take) pending;
    tail = explain take target;
  }) takes;
}
