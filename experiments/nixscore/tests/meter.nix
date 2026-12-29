let
  inherit (builtins) all attrNames elemAt filter foldl' genList head length map;
  inherit (import ../time.nix) add fraction normalize zero;
  inherit (import ../timeline.nix) meter inspect;
  inherit (import ../timeline-session.nix) edit empty reopen save;
  lib = import ../compose.nix;
  study = import ../examples/timeline/accents.nix { inherit lib; };
  base = study.timeline // { inherit (study) id; length = study.score.length; };
  take = inspect base;
  g = take.meter;
  q = normalize;
  half = fraction 1 2;
  cut = fraction 5 2;
  first = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
  change = { q = cut; denominator = 4; groups = [ 1 1 1 ]; };
  pickup = { bar = 0; pickup = 1; denominator = 8; groups = [ 3 3 ]; };
  sample = meter [ pickup ];
  split = meter [ first change ];
  positions = genList (i: fraction i 12) 360;
  roundTrip = grid: all (p: grid.at (grid.locate p) == p) positions;
  fails = input: !(builtins.tryEval (meter input)).success;
  bars = g.slices base.length;
  sum = groups: foldl' (result: b: add result b.span) zero groups;
  packed = xs: stop: sum xs == stop && all (x: !(x ? children) || sum x.children == x.span) xs;
  problem = meters: (head (inspect (base // { inherit meters; })).issues).code;
  problemAt = pos: head (inspect (base // {
    meters = { start = pickup; };
    tempos = base.tempos // { moved = { position = pos; bpm = 90; }; };
  })).issues;
  initial = empty base;
  move = edit base initial "meters" "cut" (change // { q = 3; });
  changed = reopen base move;
  checks = {
    pickup = g.locate 0 == { bar = 0; beat = 4; offset = zero; }
      && g.barAt 0 == 0 && g.barAt 1 == 1 && g.at { bar = 0; } == zero;
    pickupInsideGroup = sample.locate 0 == { bar = 0; beat = 2; offset = half; }
      && sample.at { bar = 0; beat = 2; } == zero && sample.barAt 1 == 1;
    clippedPickup = let m = head (sample.slices half); in m.partial && m.span == half
      && (head m.beats).offset == half && (head m.beats).span == half;
    missingPickup = let i = problemAt { bar = 0; beat = 1; };
      in i.code == "missing-beat" && i.group.position.beat == 2 && i.group.at == zero && i.next.at == q 1;
    outsidePickup = let i = problemAt { bar = 0; beat = 2; offset = 0; };
      in i.code == "outside-beat" && i.group.at == zero;
    split = split.barAt cut == 2 && split.barAt (fraction 11 2) == 3
      && (split.measure 1).span == cut && (split.measure 1).nominalSpan == q 4;
    cutGroup = (split.resolve { bar = 1; beat = 3; offset = half; }).code == "outside-beat"
      && (split.resolve { bar = 1; beat = 4; }).code == "missing-beat";
    fullBoundary = (meter [ first (change // { q = 4; }) ]).barAt 4 == 2;
    allStarts = map (m: m.start) bars == map q [ 0 1 cut (fraction 11 2) 7 10 (fraction 27 2) 19 22 ];
    partial = map (m: m.bar) (filter (m: m.partial) bars) == [ 0 1 3 8 ]
      && (elemAt bars 8).stop == base.length && (elemAt bars 8).end == q 24;
    previousCutoff = let last = elemAt (g.bars base.length) 8; in last.span == q 2
      && last.stop == base.length && (elemAt last.beats 1).span == q 1;
    noGaps = sum bars == base.length && all (m: packed m.beats m.span) bars;
    endpoints = g.slices 0 == [] && length (g.slices 1) == 1 && length (g.slices cut) == 2;
    roundTrip = all roundTrip [ g sample split ];
    distant = g.barAt (g.measure 1000000).start == 1000000;
    compound = (g.measure 4).span == q 3 && g.at { bar = 4; beat = 2; } == fraction 17 2;
    nested = let m = g.measure 6; in m.numerator == 11 && m.span == fraction 11 2
      && map (b: b.at) m.beats == [ zero cut ]
      && map (c: c.span) (head m.beats).children == [ (fraction 3 2) (q 1) ];
    hierarchy = let deep = meter [ (pickup // { groups = [ 2 [ 1 [ 1 2 ] ] ]; pickup = fraction 3 2; }) ];
        group = head (deep.measure 0).beats;
      in group.beat == 2 && group.offset == half && (head group.children).beat == 2
        && length (head group.children).children == 2 && roundTrip deep;
    truncateChildren = let m = elemAt (g.slices 17) 6; in packed m.beats m.span
      && length (elemAt m.beats 1).children == 1;
    alternation = (g.measure 7).span == q 3 && (g.measure 8).span == q 2;
    replay = (changed.meter.measure 3).start == q 6 && (changed.meter.measure 4).start == fraction 15 2
      && builtins.fromJSON (save base move) == move;
    conflictingCoordinates = problem { start = first; fixed = change; next = first // { bar = 2; }; }
      == "duplicate-meter";
    duplicateQ = problem { start = first; a = change; b = change // { q = { num = 10; den = 4; }; }; }
      == "duplicate-meter";
    overlap = problem { start = pickup; cut = change // { q = half; }; } == "partial-overlap"
      && problem { start = first // { short = 3; }; cut = change; } == "partial-overlap";
    invalid = all fails [
      [ (first // { short = 4; }) ] [ (first // { short = 0; }) ] [ (first // { pickup = 1; }) ]
      [ (pickup // { pickup = 3; }) ] [ (pickup // { short = 1; }) ] [ (first // { bar = 0; }) ]
      [ first (change // { q = 0; }) ] [ first (change // { bar = 2; }) ]
      [ (first // { groups = [ 1 [] ]; }) ] [ (first // { groups = [ [ 1 (-1) ] ]; }) ]
    ];
  };
  failed = filter (name: !checks.${name}) (attrNames checks);
in if failed == [] then { passed = length (attrNames checks); inherit failed; }
   else throw "Failed meter checks: ${builtins.toJSON failed}"
