# One global, rational grid. A section may start with one partial bar.
# Fixed q markers cut the preceding section. Only the first bar can be a pickup.
let
  inherit (builtins) all attrNames div elemAt filter foldl' genList head
    isAttrs isInt isList length map sort tail;
  inherit (import ./time.nix) add subtract multiply normalize fraction less valid positive zero;
  natural = n: isInt n && n > 0;
  lastMatching = pred: xs: foldl' (prev: x: if pred x then x else prev) null xs;
  validGroup = g: natural g || isList g && g != [] && all validGroup g;
  units = g: if isList g then foldl' builtins.add 0 (map units g) else g;
  nominal = m: fraction (4 * units m.groups) m.denominator;
  validMeter = m:
    isAttrs m && all (k: builtins.elem k [ "bar" "q" "denominator" "groups" "pickup" "short" ]) (attrNames m)
    && natural (m.denominator or null) && isList (m.groups or null) && validGroup m.groups
    && (if m ? pickup then m.bar or null == 0 && !(m ? q || m ? short)
        else if m ? q then !(m ? bar) && positive m.q
        else natural (m.bar or null))
    && (let span = m.pickup or (m.short or null);
        in !(m ? pickup || m ? short) || positive span && less span (nominal m));

  firstSpan = s: normalize (s.pickup or (s.short or s.span));
  startOf = s: bar: if bar == s.bar then s.start else
    add (add s.start (firstSpan s)) (multiply (bar - s.bar - 1) s.span);
  barOf = s: q:
    let
      after = subtract q (add s.start (firstSpan s));
      count = multiply after (fraction s.span.den s.span.num);
    in if less after 0 then s.bar else s.bar + 1 + div count.num count.den;

  # Merge the two ordered streams, deriving only the *next* boundary.
  # Never predict the position of a bar across an intervening fixed change.
  plan = changes:
    let
      bars = sort (a: b: a.bar < b.bar) (filter (m: m ? bar) changes);
      fixed = sort (a: b: less a.q b.q) (filter (m: m ? q) changes);
      conflict = code: a: b: { issues = [ { inherit code; ids = [ a.id b.id ]; } ]; };
      walk = acc: prev: bs: qs:
        let
          b = head bs;
          f = head qs;
          atBar = startOf prev b.bar;
          atQ = normalize f.q;
          useQ = qs != [] && (bs == [] || less atQ atBar);
          at = if useQ then atQ else atBar;
          within = barOf prev atQ;
          bar = if useQ then within + (if startOf prev within == atQ then 0 else 1) else b.bar;
          row = if useQ then f else b;
          section = row // { inherit bar; start = at; span = nominal row; };
        in if bs == [] && qs == [] then { issues = []; sections = acc; }
        else if bs != [] && b.bar <= prev.bar then conflict "duplicate-meter" prev b
        else if qs != [] && !less prev.start atQ then conflict "duplicate-meter" prev f
        else if qs != [] && bs != [] && atQ == atBar then conflict "duplicate-meter" b f
        else if useQ && (prev ? pickup || prev ? short) && less atQ (startOf prev (prev.bar + 1))
          then conflict "partial-overlap" prev f
        else walk (acc ++ [ section ]) section (if useQ then bs else tail bs) (if useQ then tail qs else qs);
      first = (head bars) // { start = zero; span = nominal (head bars); };
    in if bars == [] || first.bar > 1 then { issues = [ { code = "missing-first-meter"; } ]; }
       else walk [ first ] first (tail bars) fixed;

  # Keep nominal group numbers and offsets, even when the pickup starts
  # inside a group. 'at' and 'span' describe only its playable intersection.
  groupsIn = unit: left: right: groups:
    let
      entries = genList (i:
        let
          raw = elemAt groups i;
          start = if i == 0 then zero else (elemAt entries (i - 1)).end;
          end = add start (multiply (units raw) unit);
          lo = if less start left then left else start;
          hi = if less right end then right else end;
        in {
          inherit end;
          visible = less lo hi;
          value = { beat = i + 1; at = subtract lo left; span = subtract hi lo; }
            // (if lo == start then {} else { offset = subtract lo start; })
            // (if isList raw then {
              children = groupsIn unit (subtract lo start) (subtract hi start) raw;
            } else {});
        }) (length groups);
    in map (g: g.value) (filter (g: g.visible) entries);

  build = rows:
    let
      sections = map (row:
        let unit = fraction 4 row.denominator;
        in (removeAttrs row [ "id" ]) // {
          inherit unit;
          numerator = units row.groups;
          beats = groupsIn unit zero row.span row.groups;
        }) rows;
      signatures = map (row: (removeAttrs row [ "start" "span" ]) // {
        at = row.start;
        numerator = units row.groups;
        groups = map units row.groups;
      } // (if all isInt row.groups then {} else { grouping = row.groups; })) rows;
      first = (head sections).bar;
      validBar = n: isInt n && n >= first;
      sectionAt = bar: lastMatching (s: s.bar <= bar) sections;
      start = bar: startOf (sectionAt bar) bar;
      slice = bar: until:
        let
          s = sectionAt bar;
          at = start bar;
          end = start (bar + 1);
          stop = if until != null && less until end then normalize until else end;
          span = subtract stop at;
          left = if bar == 0 then subtract s.span (firstSpan s) else zero;
          partial = less span s.span;
          beats = if partial then groupsIn s.unit left (add left span) s.groups else s.beats;
        in (removeAttrs s [ "pickup" "short" "q" ]) // {
          inherit bar end stop span partial beats;
          nominalSpan = s.span;
          start = at;
        };
      measure = bar: if validBar bar then slice bar null else throw "Invalid bar number";
      locate = q:
        if !(valid q && !less q 0) then throw "Expected a nonnegative score position" else
        let
          s = lastMatching (x: !less q x.start) sections;
          bar = barOf s q;
          m = measure bar;
          within = subtract q m.start;
          group = lastMatching (b: !less within b.at) m.beats;
        in { inherit bar; inherit (group) beat; offset = add (group.offset or 0) (subtract within group.at); };
      resolve = pos:
        let
          m = measure pos.bar;
          beat = pos.beat or (head m.beats).beat;
          group = lastMatching (g: g.beat == beat) m.beats;
          offset = pos.offset or (group.offset or 0);
          delta = subtract offset (group.offset or 0);
          fail = code: { inherit code; position = pos; };
        in if valid pos then
          if less pos 0 then fail "negative-position" else { at = normalize pos; }
        else if !(isAttrs pos && all (k: builtins.elem k [ "bar" "beat" "offset" ]) (attrNames pos)
            && validBar (pos.bar or null) && natural (pos.beat or 1) && valid (pos.offset or 0))
          then fail "invalid-position"
        else if group == null then fail "missing-beat"
        else if less delta 0 || !less delta group.span then fail "outside-beat"
        else { at = add m.start (add group.at delta); };
      at = pos:
        let result = resolve pos;
        in result.at or (throw (builtins.toJSON result));
      barAt = q:
        let p = locate q;
        in if start p.bar == normalize q then p.bar else throw "Not a bar boundary";
      slices = until:
        let
          p = locate until;
          count = p.bar - first + (if start p.bar == normalize until then 0 else 1);
        in genList (i: slice (i + first) until) count;
      # Legacy bars expose the full final measure with a separate stop.
      # Use slices to generate only the portion that fits before the cutoff.
      bars = until: map (m: if m.stop == m.end then m else
        (measure m.bar) // { inherit (m) partial stop; }) (slices until);
    in { inherit sections signatures measure locate resolve at barAt bars slices; };
  create = changes:
    let
      indexed = genList (i: (elemAt changes i) // { id = toString i; }) (length changes);
      result = plan indexed;
    in if !(isList changes && all validMeter changes) || result.issues != []
       || map (x: x.id) result.sections != map (x: x.id) indexed
       then throw "Expected valid meters in chronological order"
       else build result.sections;
in { inherit validMeter plan build create; }
