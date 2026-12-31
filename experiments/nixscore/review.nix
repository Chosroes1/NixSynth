# Compare evidence from the selected event with the newly evaluated score.
# Reject unresolved edits before resolving, even if the old address exists.
let
  inherit (builtins) filter groupBy head length map toJSON;
  inherit (import ./edits.nix) resolve;
  inherit (import ./pitch_edit.nix) scale;
  key = ref: toJSON ref;
  sourceKey = ref: v: toJSON [ ref.pattern ref.event (v.occurrence or null) ];
  describe = event: { inherit (event) ref; inherited = event.value; };
  rule = v: v.identity.rule or (if v ? occurrence then "named" else "unverified");
  handwritten = v: (v.handwriting._type or null) == "nixscore-handwriting-1";
  position = ref: v: toJSON [ ref.path ref.pattern v.at ];
  musical = v: removeAttrs v [ "identity" "handwriting" ];
in score: changes:
let
  byRef = groupBy (e: key e.ref) score.events;
  bySource = groupBy (e: sourceKey e.ref e.value) score.events;
  # Lazily built for the handwriting experiment. A possible rename is only
  # a review hint, even when exactly one note has the same inherited values.
  byPosition = groupBy (e: position e.ref e.value) (filter (e: handwritten e.value) score.events);
  byTarget = groupBy (change: key change.edit.ref) changes;
  check = change:
    let
      inherit (change) basis edit mode;
      inherit (edit) ref;
      old = basis.inherited;
      direct = byRef.${key ref} or [];
      here = if length direct == 1 then head direct else null;
      named = old ? occurrence;
      matches = bySource.${sourceKey ref old} or [];
      code =
        if basis.ref != ref then "invalid-basis"
        else if length byTarget.${key ref} > 1 then "duplicate-edit"
        else if length direct > 1 then "ambiguous-target"
        else if here == null then
          if !named || matches == [] then "missing-target"
          else if length matches > 1 then "ambiguous-occurrence"
          else "moved"
        else if (here.value.occurrence or null) != (old.occurrence or null) then "reused-path"
        else if rule here.value != rule old then "changed-rule"
        else if mode == "exact" then (if here.value == old then null else "changed-snapshot")
        else if named && length matches > 1 then "ambiguous-occurrence"
        else if rule old == "unverified" && here.value != old then "needs-review"
        else if edit ? pitchEdit.degrees && scale old != scale here.value then "changed-scale"
        else null;
      suggestions =
        if code == null then []
        else if !handwritten old then matches
        else if code == "missing-target" ||
          (rule old == "unverified" && builtins.elem code [ "needs-review" "changed-snapshot" ])
        then filter (e: e.ref != ref && musical e.value == musical old)
          (byPosition.${position ref old} or [])
        else if code == "changed-snapshot" then [ here ]
        else matches;
    in {
      inherit code ref mode basis;
      rule = rule old;
      direct = if here == null then null else describe here;
      candidates = map describe suggestions;
    };
  rows = map (change: { inherit change; verdict = check change; }) changes;
  checks = map (row: row.verdict) rows;
  valid = filter (row: row.verdict.code == null) rows;
  result = resolve score (map (row: row.change.edit) valid);
in {
  inherit checks;
  after = result // {
    issues = (map (c: { inherit (c) code ref; }) (filter (c: c.code != null) checks))
      ++ result.issues;
  };
}
