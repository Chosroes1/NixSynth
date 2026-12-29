# Apply named marker edits before deriving events and velocity columns.
{ original, path, args }:
let
  inherit (builtins) attrNames foldl' isAttrs;
  inherit (import ./timeline-session.nix) empty edit reopen;
  base = (original.timeline or {
    meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
    tempos.start = { position = 0; inherit (original) bpm; };
  }) // {
    id = original.id or path;
    length = if original ? arrange then grid: (original.arrange grid).length
             else original.score.length;
  };
  initial = empty base;
  current = args.timing or initial;
  patch = args.patch or {};
  apply = prev: kind:
    if !(builtins.elem kind [ "meters" "tempos" ] && isAttrs patch.${kind})
    then throw "Expected meters or tempos patch"
    else foldl' (s: id: edit base s kind id patch.${kind}.${id}) prev (attrNames patch.${kind});
  timing = foldl' apply current (attrNames patch);
  take = reopen base timing;
  opening = (builtins.head take.report.speeds).bpm;
  # Existing mix functions take one numeric BPM to configure fixed delays.
  bpm = if isAttrs opening then 1.0 * opening.num / opening.den else opening;
in if !(original ? timeline) && timing == initial then {
  source = original; fields = {}; issues = [];
} else if original ? timeline && original ? bpm then throw "Use either timeline or bpm"
else {
  inherit (take) issues;
  fields = { timeline = take.report; } // (if timing == initial then {} else { inherit timing; });
  source = original // { inherit bpm; } // (if original ? arrange
    then { score = original.arrange take.meter; } else {});
}
