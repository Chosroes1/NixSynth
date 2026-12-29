let
  inherit (builtins) all attrNames elemAt filter fromJSON genList head length map;
  inherit (import ../time.nix) fraction normalize zero;
  inherit (import ../timeline.nix) meter inspect;
  inherit (import ../timeline-session.nix) empty edit save reopen;
  inherit (import ../examples/timeline/sketch.nix) base sessions take prepare report render;
  inherit (sessions) original fixed follow;
  q = normalize;
  fails = x: !(builtins.tryEval (builtins.deepSeq x true)).success;
  first = base.meters.start;
  six = { bar = 2; denominator = 8; groups = [ 3 3 ]; };
  seven = { bar = 3; denominator = 8; groups = [ 2 2 3 ]; };
  grid = meter [ first six seven ];
  changed = meter [ first six (seven // { groups = [ 3 2 2 ]; }) ];
  points = genList (i: fraction i 12) 300;
  addTempo = s: pos: edit base s "tempos" "other" { position = pos; bpm = 104; };
  bad = addTempo follow { bar = 2; beat = 4; };
  code = s: (head (take s).issues).code;
  shifted = edit base follow "tempos" "slow" { position.bar = 3; bpm = 104; };
  fast = (take shifted).clock;
  half = fraction 1 2;
  constant = (inspect (base // { tempos.first = { position = 0; bpm = 104; }; })).clock;
  revised = base // { tempos = base.tempos // { slow = { position = 8; bpm = 80; }; }; };
  restored = fromJSON (save base follow);
  preview = import ../examples/timeline/preview.nix;
  ramps = import ../examples/timeline/ramps.nix;
  checks = {
    indirectlyMoved = let change = head preview.changeMeter.changes.tempos;
      in change.old.position == change.new.position && change.old.at == q 8 && change.new.at == q 7;
    bpmChange = preview.changeBpm.changes.cursor.new.seconds == fraction 25 6
      && preview.undo.changes.cursor.new == preview.changeBpm.changes.cursor.old;
    cancel = preview.cancel.changes.meters == [] && preview.cancel.changes.tempos == [];
    conflict = preview.conflict.changes == null && (head preview.conflict.issues).code == "missing-beat";
    removed = (head preview.deleteTempo.changes.tempos).new == null;
    rampAxis = ramps.slower.byTime.seconds == fraction 8 3
      && ramps.slower.byPosition.seconds == fraction 17792 6435;
    rampDirection = ramps.slower.byPosition.seconds == ramps.faster.byPosition.seconds
      && ramps.faster.byTime.halfway != ramps.slower.byTime.halfway;
    starts = map (m: m.start) grid.sections == map q [ 0 4 7 ];
    unit = (grid.measure 2).unit == half;
    compound = grid.at { bar = 2; beat = 2; } == fraction 11 2;
    simple = (take follow).meter.at { bar = 2; beat = 2; } == q 5;
    seven = (grid.measure 3).span == fraction 7 2 && (grid.measure 3).numerator == 7;
    regroup = (grid.locate 8).beat == 2 && (changed.locate 8).beat == 1
      && grid.barAt (fraction 21 2) == changed.barAt (fraction 21 2);
    lookup = all (p: grid.at (grid.locate p) == p) points;
    distant = grid.barAt (grid.measure 1000000).start == 1000000;
    triplet = grid.locate (fraction 28 3) == { bar = 3; beat = 3; offset = fraction 1 3; };
    endpoint = length (grid.bars 7) == 2 && grid.bars 0 == [] && grid.barAt 7 == 3;
    short = let m = elemAt (grid.bars 9) 2; in m.partial && m.end == fraction 21 2 && m.stop == q 9;
    midBar = fails (grid.barAt 5);
    invalid = all (input: fails (meter input)) [
      [] [ six ] [ first first ] [ first seven six ] [ (first // { groups = []; }) ]
      [ (first // { groups = [ 1 0 ]; }) ] [ (first // { denominator = 0; }) ]
    ];
    badPosition = all (p: fails (grid.at p)) [
      (-1) 0.5 { bar = 1; extra = 2; } { bar = 0; } { bar = 2; beat = 3; }
      { bar = 1; offset = 1; } { bar = 2; offset = -1; } { bar = 3; beat = 0; }
    ];
    missingBeat = code bad == "missing-beat" && (head (take bad).issues).id == "other";
    suggestions = let i = head (take bad).issues;
      in i.group == { position = { bar = 2; beat = 3; }; at = q 6; }
        && i.next == { position.bar = 3; at = q 7; } && i.bpm == 104;
    outsideGroup = let i = head (take (addTempo follow { bar = 2; beat = 2; offset = 1; })).issues;
      in i.code == "outside-beat" && i.group.at == q 5;
    review = let i = head (reopen revised fixed).issues;
      in i.after == fixed.tempos.slow.after && i.expected == fixed.tempos.slow.before
        && i.current == revised.tempos.slow;
    blocked = fails (save base bad) && fails (render bad) && fails ((take bad).clock.frame 44100 2);
    fix = (take (addTempo bad 6)).issues == [];
    invalidBpm = code (edit base follow "tempos" "slow" { position = 7; bpm = 0; }) == "invalid-tempo";
    collision = code (addTempo follow 7) == "duplicate-tempo";
    meterCollision = code (edit base follow "meters" "same" six) == "duplicate-meter";
    end = code (addTempo follow 12) == "outside-score";
    noFirst = code (edit base follow "meters" "start" null) == "missing-first-meter"
      && code (edit base follow "tempos" "start" null) == "missing-first-tempo";
    offGrid = code (addTempo follow { bar = 1; beat = 1; offset = 1; }) == "outside-beat";
    exact104 = constant.seconds 13 == fraction 15 2 && constant.frame 44100 13 == 330750;
    rationalBpm = (inspect (base // { tempos.first = { position = 0; bpm = fraction 201 2; }; }))
      .clock.seconds 1 == fraction 40 67;
    segment = fast.seconds 7 == fraction 7 2 && fast.seconds 20 == q 11;
    inverse = all (p: fast.fromSeconds (fast.seconds p) == p) points;
    frames = all (p: let i = fast.frame 44100 p; in fast.frame 44100 (fast.fromFrame 44100 i) == i) points;
    negative = fails (fast.fromSeconds (-1)) && fails (fast.fromFrame 44100 (-1));
    sameOld = report.original.frames == report.pinned.frames;
    pin = report.fixed.frames == { on = 132300; off = 220500; };
    followBar = report.follow.frames == { on = 132300; off = 242550; };
    cursor = report.follow.cursor.seconds == fraction 9 2 && report.fixed.cursor.seconds == q 4
      && report.follow.cursor.location == report.fixed.cursor.location;
    untouched = (prepare (take original) false) == (prepare (take follow) false);
    generated = report.original.accents != report.follow.accents
      && report.follow.accents == report.fixed.accents;
    hand = (head (filter (e: e.edit != null) (prepare (take follow) true).events)).effective.duration == q 3;
    undo = edit base follow "meters" "turn" null == original && empty base == original;
    delete = length (take (edit base follow "tempos" "slow" null)).report.speeds == 1;
    saveAgain = restored == follow && save base restored == save base follow;
    stale = (head (reopen revised fixed).issues).code == "changed-marker"
      && fails (save revised fixed) && (reopen revised follow).issues == [];
    wrongProject = fails (take (follow // { project = "other"; }));
    wrongFormat = fails (take (follow // { format = "onset-study-1"; }));
    malformed = fails (take (follow // { meters = { x = {}; }; }));
  };
  failed = filter (name: !checks.${name}) (attrNames checks);
in if failed == [] then { passed = length (attrNames checks); inherit failed; }
   else throw "Failed timeline checks: ${builtins.toJSON failed}"
