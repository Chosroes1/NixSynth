# Named markers on one arranged score. Keep the author's coordinate in the
# definition and the computed quarter-note position in the inspection report.
let
  inherit (builtins) attrNames attrValues concatMap filter groupBy head
    isAttrs isString length map sort toJSON;
  inherit (import ./time.nix) positive normalize multiply fraction less zero;
  inherit (import ./meter.nix) validMeter create;
  meter = create;
  period = bpm:
    let q = normalize bpm;
    in multiply 60000000 (fraction q.den q.num);
  named = xs: map (id: xs.${id} // { inherit id; }) (attrNames xs);
  issue = code: id: { inherit code id; };
  duplicates = code: key: xs:
    concatMap (group: if length group == 1 then [] else
      [ { inherit code; ids = map (m: m.id) group; } ])
      (attrValues (groupBy (x: toJSON (key x)) xs));
  inspect = { id, length, meters, tempos }:
    let
      invalid = xs: pred: code: concatMap (key:
        if key != "" && pred xs.${key} then [] else [ (issue code key) ]) (attrNames xs);
      malformed = invalid meters validMeter "invalid-meter"
        ++ invalid tempos (t: isAttrs t && attrNames t == [ "bpm" "position" ]
          && positive t.bpm) "invalid-tempo";
      ordered = sort (a: b: a.bar < b.bar) (named meters);
      badBars = duplicates "duplicate-meter" (x: x.bar) ordered
        ++ (if ordered == [] || (head ordered).bar != 1 then [ { code = "missing-first-meter"; } ] else []);
      grid = meter (map (m: removeAttrs m [ "id" ]) ordered);
      signatures = map (m: m // {
        at = (grid.measure m.bar).start;
        numerator = (grid.measure m.bar).numerator;
      }) ordered;
      located = map (t: t // (grid.resolve t.position)) (named tempos);
      valid = sort (a: b: less a.at b.at) (filter (t: t ? at) located);
      # Meter-driven arrangements may change length when the grid changes.
      span = if builtins.isFunction length then length grid else length;
      checkBounds = m: if less m.at span then [] else [ (issue "outside-score" m.id) ];
      badTimes = concatMap checkBounds signatures
        ++ concatMap (t: if t ? code then [ (removeAttrs t [ "bpm" ]) ] else checkBounds t) located
        ++ duplicates "duplicate-tempo" (t: t.at) valid
        ++ (if valid == [] || (head valid).at != zero then [ { code = "missing-first-tempo"; } ] else []);
      issues = if malformed != [] then malformed else if badBars != [] then badBars else
        assert positive span; badTimes;
      speeds = map (t: t // { tempo = period t.bpm; }) valid;
      ready = x: if issues == [] then x else throw "Unresolved timeline: ${toJSON issues}";
    in assert isString id && id != "" && (builtins.isFunction length || positive length) && isAttrs meters && isAttrs tempos;
    {
      inherit issues;
      meter = ready grid;
      clock = ready (import ./clock.nix speeds);
      report = ready { inherit signatures speeds; };
    };
in { inherit meter inspect; }
