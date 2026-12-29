# One-based bars and beats. A beat is one explicit group of denominator units.
# Positions and offsets always count quarter notes. Sections extend indefinitely.
let
  inherit (builtins) all attrNames deepSeq div elemAt foldl' genList
    isAttrs isInt isList length;
  inherit (import ./time.nix) add subtract multiply normalize fraction less valid zero;
  natural = n: isInt n && n > 0;
  lastMatching = pred: xs: foldl' (prev: x: if pred x then x else prev) null xs;
  validMeter = m:
    isAttrs m && attrNames m == [ "bar" "denominator" "groups" ]
    && natural m.bar && natural m.denominator && isList m.groups
    && m.groups != [] && all natural m.groups;
in {
  inherit validMeter;
  create = changes:
    let
      # Accumulate section starts once. No enumeration of previous bars per query.
      sections = genList (i:
        let
          input = elemAt changes i;
          inherit (input) bar denominator groups;
          previous = elemAt sections (i - 1);
          start = if i == 0 then zero else
            add previous.start (multiply (bar - previous.bar) previous.span);
          unit = fraction 4 denominator;
          numerator = foldl' builtins.add 0 groups;
          span = multiply numerator unit;
          beats = genList (j:
            let
              prior = elemAt beats (j - 1);
              at = if j == 0 then zero else add prior.at prior.span;
            in { beat = j + 1; inherit at; span = multiply (elemAt groups j) unit; }
          ) (length groups);
        in
        if !validMeter input
        then throw "Invalid meter at index ${toString i}"
        else if (if i == 0 then bar != 1 else bar <= previous.bar)
        then throw "Meters must start at bar 1 and increase strictly"
        else input // { inherit start span unit numerator beats; }
      ) (length changes);
      measure = bar:
        if !natural bar then throw "Expected a positive bar number" else
        let
          section = lastMatching (s: s.bar <= bar) sections;
          start = add section.start (multiply (bar - section.bar) section.span);
        in section // { inherit bar start; end = add start section.span; };
      locate = q:
        if !(valid q && !less q 0) then throw "Expected a nonnegative score position" else
        let
          s = lastMatching (x: !less q x.start) sections;
          count = multiply (subtract q s.start) (fraction s.span.den s.span.num);
          bar = s.bar + div count.num count.den;
          within = subtract q (measure bar).start;
          group = lastMatching (b: !less within b.at) s.beats;
        in { inherit bar; inherit (group) beat; offset = subtract within group.at; };
      # Invalidated addresses can be inspected without evaluating a dependent clock.
      resolve = pos:
        let
          beat = pos.beat or 1;
          offset = pos.offset or 0;
          m = measure pos.bar;
          group = elemAt m.beats (beat - 1);
          fail = code: { inherit code; position = pos; };
        in if valid pos then
          if less pos 0 then fail "negative-position" else { at = normalize pos; }
        else if !(isAttrs pos && all (k: builtins.elem k [ "bar" "beat" "offset" ]) (attrNames pos)
            && natural (pos.bar or null) && natural beat && valid offset)
          then fail "invalid-position"
        else if beat > length m.beats then fail "missing-beat"
        else if less offset 0 || !less offset group.span then fail "outside-beat"
        else { at = add m.start (add group.at offset); };
      at = pos:
        let result = resolve pos;
        in result.at or (throw (builtins.toJSON result));
      # Refuse implicit split bars. Existing bars may be truncated by the score end.
      barAt = q:
        let p = locate q;
        in if p.beat == 1 && p.offset == zero then p.bar else throw "Not a bar boundary";
      bars = until:
        let
          p = locate until;
          count = if p.beat == 1 && p.offset == zero then p.bar - 1 else p.bar;
        in genList (i:
          let m = measure (i + 1);
              partial = less until m.end;
          in m // { inherit partial; stop = if partial then normalize until else m.end; }
        ) count;
    in if !isList changes || changes == [] then throw "Expected at least one meter"
       else deepSeq sections { inherit sections measure locate resolve at barAt bars; };
}
