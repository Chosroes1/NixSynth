# Named markers on one arranged score. Keep the author's coordinate in the
# definition and the computed quarter-note position in the inspection report.
let
  inherit (builtins) attrNames attrValues concatMap filter groupBy head
    isAttrs isString length map sort toJSON;
  inherit (import ./time.nix) positive normalize multiply fraction less zero;
  inherit (import ./meter.nix) validMeter create plan build;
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
        ++ invalid tempos (t: isAttrs t && positive (t.bpm or null)
          && (attrNames t == [ "bpm" "position" ] ||
              attrNames t == [ "bpm" "position" "ramp" ] && builtins.elem t.ramp [ "q" "seconds" ])) "invalid-tempo";
      planned = plan (named meters);
      grid = build planned.sections;
      inherit (grid) signatures;
      located = map (t: t // (grid.resolve t.position)) (named tempos);
      valid = sort (a: b: less a.at b.at) (filter (t: t ? at) located);
      # Meter-driven arrangements may change length when the grid changes.
      span = if builtins.isFunction length then length grid else length;
      checkBounds = m: if less m.at span then [] else [ (issue "outside-score" m.id) ];
      count = builtins.length valid;
      last = builtins.elemAt valid (count - 1);
      closesRamp = t: count >= 2 && t.id == last.id && !(t ? ramp)
        && (builtins.elemAt valid (count - 2)) ? ramp && t.at == normalize span;
      # Offer coordinates on the proposed grid even when no clock can be built.
      # A suggestion can still collide or exceed the score. Recheck the whole draft.
      checkTempo = t:
        if !(t ? code) then (if closesRamp t then [] else checkBounds t)
        else if !(builtins.elem t.code [ "missing-beat" "outside-beat" ])
          then [ (removeAttrs t [ "bpm" ]) ]
        else let
          inherit (t.position) bar;
          groups = (grid.measure bar).beats;
          requested = t.position.beat or (head groups).beat;
          beat = if requested < (head groups).beat then (head groups).beat
                 else if t.code == "missing-beat" then (builtins.elemAt groups (builtins.length groups - 1)).beat
                 else requested;
          option = position: { inherit position; at = grid.at position; };
        in [ (t // {
          kind = "tempos";
          group = option { inherit bar beat; };
          next = option { bar = bar + 1; };
        }) ];
      badTimes = concatMap checkBounds signatures
        ++ concatMap checkTempo located
        ++ duplicates "duplicate-tempo" (t: t.at) valid
        ++ (if valid != [] && last ? ramp && count == builtins.length located
            then [ (last // { code = "missing-ramp-end"; kind = "tempos"; }) ] else [])
        ++ (if valid == [] || (head valid).at != zero then [ { code = "missing-first-tempo"; } ] else []);
      issues = if malformed != [] then malformed else if planned.issues != [] then planned.issues else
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
