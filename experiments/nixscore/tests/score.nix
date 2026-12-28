let
  inherit (builtins) head length map;
  s = import ../score.nix;
  inherit (import ../edits.nix) resolve trace playable;
  t = s.time;
  example = import ../examples/verse.nix;
  comparison = import ../examples/identity.nix;
  generator = import ../examples/generator.nix;
  policies = map (g: g.results) [ generator.ordinal generator.slot generator.beat ];
  paths = import ../examples/relocation.nix;
  lineage = import ../examples/lineage.nix;
  q = t.normalize;
  third = t.fraction 1 3;
  hit = { at = 0; duration = third; pitch = 69; };
  unit = s.pattern "u" { length = third; events = { inherit hit; }; };
  triplet = s.repeat 3 unit;
  duo = s.pattern "u" { length = 1; events = { inherit hit; twin = hit; }; };
  ref = { path = []; pattern = "u"; event = "hit"; };
  edit = { inherit ref; transpose = 1; };
  checkIssue = score: edits: code: (head (resolve score edits).issues).code == code;
  fails = expr: !(builtins.tryEval (builtins.deepSeq expr true)).success;
  parallel = s.par [ (s.place "left" unit) (s.place "right" duo) ];
  nested = s.repeatNamed [ "a" "b" ] (s.stretch 2 (s.transpose 7 parallel));
  target = ref // { path = [ "b" "right" ]; };
  offset = { ref = target; shift = third; transpose = -2; set.duration = 2; };
  changed = resolve nested [ offset ];
  match = head (trace changed target);
  sameTime = (playable (resolve duo [ edit ])).events;
  muted = resolve duo [ { inherit ref; mute = true; } ];
  tag = result: (head result.changed).tag;
  silence = s.pattern "rest" { length = 2; };
  slash = s.par [
    (s.place "a/b" unit)
    (s.place "a" (s.repeatNamed [ "b" ] unit))
  ];
  tests = (import ./tempo.nix) // {
    starts = map (e: e.at) example.edited == map q [ 0 4 8 ];
    rests = example.length == q 12;
    isolated = map (e: e.pick) example.edited == [ 0.215 0.215 0.4 ];
    prototype = example.trace.origin.params.pick == 0.215;
    siblingParameter = example.trace.effective.params.damping == 0.6;
    rebase = map (e: e.pitch) example.inheritedChange == [ 72 72 72 ]
      && map (e: e.pick) example.inheritedChange == [ 0.215 0.215 0.4 ];
    removed = example.removed == [ { code = "missing-target"; ref = example.trace.ref; } ];
    thirds = triplet.length == q 1 && map (e: e.value.at) triplet.events
      == [ t.zero third (t.fraction 2 3) ];
    cancellation = t.add third (t.fraction (-2) 6) == t.zero;
    crossCancel = t.multiply (t.fraction 4000000000 3) (t.fraction 3 4000000000) == q 1;
    negative = t.less (t.fraction (-1) 2) (t.fraction (-1) 3);
    zeroDen = fails (t.fraction 1 0);
    floatingBeat = fails (q 0.5);
    empty = s.repeat 0 unit == { events = []; length = t.zero; };
    parallelLength = parallel.length == q 1 && length parallel.events == 3;
    silence = (s.repeat 3 silence).length == q 6;
    simultaneous = map (e: e.value.pitch) sameTime == [ 70 69 ]
      && map (e: e.ref.event) sameTime == [ "hit" "twin" ];
    reversibleMute = length (playable muted).events == 1 && length muted.events == 2
      && length (playable (resolve duo [])).events == 2;
    trace = match.origin.pitch == 69 && match.inherited.pitch == 76
      && match.effective.pitch == 74 && match.inherited.duration == t.fraction 2 3
      && map (step: step.op) match.steps == [ "place" "transpose" "stretch" "place" ];
    shifted = match.effective.at == t.fraction 7 3;
    overhang = match.effective.duration == q 2 && changed.length == q 4;
    targetOnly = length (builtins.filter (e: e.edit != null) changed.events) == 1;
    pathBoundaries = map (e: e.value.pitch) (playable (resolve slash [
      { ref = ref // { path = [ "a/b" ]; }; transpose = 3; }
    ])).events == [ 72 69 ];
    generatedIds = s.eventSet [
      { name = "hit"; value = hit; } { name = "twin"; value = hit; }
    ] == { inherit hit; twin = hit; };
    duplicateGenerated = fails (s.eventSet [
      { name = "hit"; value = hit; } { name = "hit"; value = hit // { pitch = 72; }; }
    ]);
    emptyGenerated = fails (s.eventSet [ { name = ""; value = hit; } ]);
    duplicateKeys = fails (s.repeatNamed [ "a" "a" ] unit);
    invalidDuration = fails (s.mapNotes "bad" (v: v // { duration = 0; }) unit);
    invalidStretch = fails (s.stretch 0 unit);
    mapNotes = (head (s.mapNotes "accent" (v: v // { velocity = 1; }) unit).events).value.velocity == 1;
    noFallback = checkIssue (s.pattern "other" { length = 1; events = { inherit hit; }; })
      [ edit ] "missing-target";
    duplicate = checkIssue unit [ edit edit ] "duplicate-edit";
    invalidMute = checkIssue unit [ { inherit ref; mute = 1; } ] "invalid-value";
    malformedTime = checkIssue unit [ { inherit ref; shift = { num = 1; den = 0; }; } ] "invalid-value";
    wrongType = checkIssue unit [ { inherit ref; set = null; } ] "invalid-value";
    noRef = checkIssue unit [ {} ] "invalid-reference";
    invalidPitch = fails (s.mapNotes "bad" (v: v // { pitch = null; }) unit);
    negativeCount = fails (s.repeat (-1) unit);
    nonNote = checkIssue (s.pattern "u" {
      length = 1; events.hit = { kind = "midi"; at = 0; };
    }) [ edit ] "not-a-note";
    ambiguous = checkIssue (unit // { events = unit.events ++ unit.events; }) [ edit ] "ambiguous-target";
    blocked = fails (playable (resolve unit [ edit edit ]));
    typo = checkIssue unit [ { inherit ref; set.pich = 70; } ] "unknown-field";
    beforeZero = checkIssue unit [ { inherit ref; shift = -1; } ] "negative-onset";
    duration = checkIssue unit [ { inherit ref; set.duration = 0; } ] "invalid-duration";
    conflict = checkIssue unit [ (edit // { set.pitch = 70; }) ] "conflicting-pitch";
    pulseOrigin = builtins.all (p: p.initial.effective.at == t.fraction 9 4
      && p.initial.effective.number == 4 && p.initial.effective.velocity == 0.35) policies;
    pulseDenser = map (p: p.denser.effective.number) policies == [ 4 5 5 ];
    pulseGrid = map (p: p.finerAndDenser.effective.at) policies
      == [ (t.fraction 13 8) (t.fraction 9 8) (t.fraction 9 4) ];
    pulseGone = builtins.all (p: p.thinned.status == "missing-target") policies;
    pulseQuantize = generator.ordinal.results.exactFifths.effective.at == t.fraction 12 5
      && generator.beat.results.exactFifths.status == "missing-target";
    pulseFiner = generator.ordinal.results.finer.effective.at == t.fraction 19 8
      && generator.slot.results.finer.status == "missing-target";
    fourIntents = map (e: e.pitch) lineage.initial == [ 69 69 70 70 70 ]
      && map (e: e.pitch) lineage.changed == [ 72 72 73 73 70 ];
    sharedVariation = map (e: e.transforms) lineage.changed == [ [] [] [ "accent" ] [ "accent" ] [] ];
    localOnly = map (e: e.local) lineage.changed == [ false true false false false ];
    independent = map (e: e.originPitch) lineage.changed == [ 72 72 72 72 70 ];
    tokenStable = paths.changedPitch.guarded == "matched";
    tokenRename = paths.renamed.guarded == "moved" && paths.renamed.byPath == "missing-target";
    tokenMove = paths.moved.guarded == "moved" && (head paths.moved.suggested).path == [ "bridge" "C" ];
    reused = paths.replaced.byPath == "two" && paths.replaced.guarded == "reused-path"
      && paths.replaced.suggested == [];
    moveAndReuse = paths.movedAndReplaced.guarded == "reused-path"
      && paths.movedAndReplaced.suggested == paths.moved.suggested;
    duplicateToken = paths.duplicated.guarded == "ambiguous" && length paths.duplicated.suggested == 2;
    missingToken = paths.removed.guarded == "missing" && paths.removed.suggested == [];
    inserted = tag comparison.order.inserted.named == "C" && tag comparison.order.inserted.position == "B";
    reordered = tag comparison.order.reordered.named == "C" && tag comparison.order.reordered.position == "A";
    deleted = (head comparison.order.deleted.named.issues).code == "missing-target"
      && tag comparison.order.deleted.position == "D";
    pitchIntent = map (e: e.absolute) comparison.pitch == [ 70 70 ]
      && map (e: e.relative) comparison.pitch == [ 70 73 ];
  };
  names = builtins.attrNames tests;
  failed = builtins.filter (k: !tests.${k}) names;
in if failed == [] then { passed = length names; inherit names; }
   else throw "Failed checks: ${builtins.toJSON failed}"
