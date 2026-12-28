let
  inherit (builtins) head elemAt filter map length;
  inherit (import ../velocity-score.nix) on family perform trace compare;
  inherit (import ../examples/rules/ensemble.nix) takes report steps lighter ceiling hand new play comparisons;
  lib = import ../compose.nix;
  near = a: b: a - b < 1.0e-12 && b - a < 1.0e-12;
  equals = a: b: length a == length b && builtins.all (x: x)
    (builtins.genList (i: near (elemAt a i) (elemAt b i)) (length a));
  rejects = x: !(builtins.tryEval (builtins.deepSeq x true)).success;
  target = { path = [ "keys" "outro" "c" ]; pattern = "pulses"; event = "hit-4"; };
  tail = take: trace take target;
  path = take: map (s: s.id) (tail take).velocityPath;
  velocities = take: map (e: e.value.velocity) take.score.events;
  # Both tracks play simultaneous unisons. The two event names are distinct.
  notes = lib.line "unison" [ (lib.chord { a = 60; b = 60; } lib.third) ];
  score = (lib.project {
    id = "test"; title = "Unisons"; bpm = 90;
    tracks.one.score = notes; tracks.two.score = notes;
  }).score;
  select = family { track = "one"; pattern = "unison"; event = "b"; };
  unison = perform { inherit score; steps = [ (on select lighter) ]; };
  reversed = score // { events = builtins.genList (i: elemAt score.events (3 - i)) 4; };
  flipped = perform { score = reversed; steps = [ (on select lighter) ]; };
  original = elemAt score.events 1;
  repeated = play new [ lighter (lighter // { id = "again"; params.factor = 0.5; }) ];
  ignored = play new [ (lighter // { bypass = true; }) ceiling ];
  predicate = play new [ lighter (on (e: e.value.velocity > 0.8) ceiling) ];
  failedGroup = play new [ (lighter // { apply = _: n: if n.occurrence == "first" then 2 else 0.1; }) ceiling ];
  diff = filter (e: e.effective != (trace takes.swapped e.ref).effective) takes.fixed.after.events;
  checks = {
    old = equals report.original [ 0.64 0.6 ];
    fixed = equals report.fixed [ 0.9 0.72 0.6 ];
    dynamic = equals report.dynamic [ 0.72 0.72 0.6 ];
    swapped = equals report.swapped [ 0.9 0.72 0.48 ];
    overlapOnly = map (e: e.ref) diff == [ target ];
    orderComparison = comparisons.order.changed == [ target ] && comparisons.order.sameVelocity == [];
    manualComparison = comparisons.manual.changed == [ target ];
    masked = comparisons.masked.changed == [] && comparisons.masked.sameVelocity == [ target ];
    differentScores = rejects (compare takes.original takes.fixed);
    differentValues = rejects (compare takes.fixed (play (new // {
      score = lib.transpose 1 new.score;
    }) steps));
    reorderedComparison = (compare unison flipped).rows == [];
    conflictsNotCompared = rejects (compare takes.fixed failedGroup);
    mutatedParameters = (play new [ (lighter // { params.factor = 1.1; }) ]).issues != [];
    manual = equals report.manualFirst [ 0.9 0.72 0.4 ] && equals report.manualLast [ 0.9 0.72 0.5 ];
    order = path takes.manualFirst == [ "exception" "lighter" "ceiling" ]
      && path takes.manualLast == [ "lighter" "ceiling" "exception" ];
    members = map (g: length g.members) takes.fixed.groups == [ 2 1 ];
    identity = equals (velocities unison) [ 0.7 0.56 0.7 0.7 ];
    reordered = (trace unison original.ref) == (trace flipped original.ref);
    unselected = head score.events == head unison.score.events && score.length == unison.score.length;
    metadata = let updated = elemAt unison.score.events 1; in
      updated.origin == original.origin && updated.ref == original.ref
      && updated.value == original.value // { velocity = original.value.velocity * 0.8; }
      && length updated.steps == length original.steps + 1;
    replay = (play new steps).score == takes.fixed.score && (tail takes.fixed).inherited.velocity == 0.9;
    independent = near (tail repeated).effective.velocity 0.36 && path repeated == [ "lighter" "again" ];
    bypass = (head (tail ignored).velocityPath).bypass && (tail ignored).effective.velocity == 0.6;
    selectionUsesSource = length (elemAt predicate.groups 1).members == 15;
    empty = (perform { inherit score; steps = []; }).score == score;
    duplicateStep = rejects (play new [ lighter (on (_: false) lighter) ]).groups;
    duplicateNote = rejects (perform { score = score // { events = [ original original ]; }; steps = []; }).score;
    invalidMember = (head failedGroup.issues).code == "invalid-rule-velocity"
      && (tail failedGroup).effective.velocity == 0.9 && rejects failedGroup.score;
    sourceUnaffected = (play new [ hand ]).score != new.score && (play new []).score == new.score;
  };
  names = builtins.attrNames checks;
  failed = filter (name: !checks.${name}) names;
in if failed == [] then { passed = length names; inherit failed; }
   else throw "Failed score velocity checks: ${builtins.toJSON failed}"
