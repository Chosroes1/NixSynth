let
  inherit (builtins) head elemAt length filter;
  inherit (import ../performance-score.nix) perform trace on family compare;
  inherit (import ../examples/performance/ensemble.nix)
    new target play lift touch hand takes report comparisons pair;
  chain = import ../examples/performance/chain.nix;
  lib = import ../compose.nix;
  reject = x: !(builtins.tryEval (builtins.deepSeq x true)).success;
  ending = take: trace take target;
  path = take: (ending take).performancePath;
  value = take: (ending take).effective;
  # Independent two-pass reference, using plain mapNotes and the scalar evaluator.
  scalar = import ../velocity-score.nix;
  raised = lib.mapNotes "lift" (n: if n.occurrence == "last" && n.identity.point.ordinal == 4
    then n // { pitch = n.pitch + 12; } else n);
  attenuate = score: (scalar.perform { inherit score; steps = [
    (scalar.on (e: e.ref == target) ((import ../velocity.nix).define "byPitch"
      (_: n: if n.pitch >= 72 then n.velocity * 0.8 else n.velocity) "touch" {}))
  ]; }).score;
  sound = score: map (e: { inherit (e) ref value; }) score.events;
  unison = lib.located { file = "chord.nix"; line = 5; }
    (lib.line "chord" [ (lib.chord { a = 60; b = 60; } lib.third) ]);
  base = (lib.project {
    id = "voices"; title = "Voices"; bpm = 90;
    tracks.left.score = unison; tracks.right.score = unison;
  }).score;
  input = elemAt base.events 1;
  selected = family { track = "left"; pattern = "chord"; event = "b"; };
  change = score: perform { inherit score; steps = [ (on selected lift) (on selected touch) ]; };
  chord = change base;
  result = elemAt chord.score.events 1;
  reversed = change (base // { events = builtins.genList (i: elemAt base.events (3 - i)) 4; });
  midi = lib.pattern "control" { length = 2; events.cc = { at = 0; kind = "midi"; }; };
  problem = apply: play new [ (on pair (lift // { inherit apply; })) touch hand ];
  broken = problem (_: n: if n.occurrence == "first" then { pitch = 128; } else { pitch = 76; });
  unsupported = problem (_: _: { pitch = 65; duration = 1; });
  throws = problem (_: _: throw "deliberate failure");
  checks = {
    single = path takes.liftFirst == chain.paths.liftFirst.path
      && path takes.liftLast == chain.paths.liftLast.path;
    reference = sound takes.liftFirst.score == sound (attenuate (raised new.score))
      && sound takes.liftLast.score == sound (raised (attenuate new.score));
    overlap = comparisons.order.changed == [ target ] && report.overlap.members == [ 2 1 ]
      && length comparisons.order.rows == 1;
    masked = comparisons.masked.changed == [] && comparisons.masked.unchanged == [ target ];
    original = report.originalPitch.members == [ 1 0 ] && report.originalPitch.velocity == 0.9;
    noOp = comparisons.selection.unchanged == [ target ] && (head (path takes.liftLast)).writes == []
      && length (path takes.originalPitch) == 1;
    reselect = value takes.reselect == value takes.liftFirst && report.reselect.members == [ 1 ]
      && (builtins.head (path takes.reselect)).input.pitch == 76;
    changedSource = reject (compare takes.reselect takes.liftFirst);
    manual = report.manualFirst.velocity == 0.4 && report.manualLast.velocity == 0.5;
    bypass = (head takes.bypass.groups).state == "bypassed" && (head (path takes.bypass)).bypass;
    unisons = map (e: e.value.pitch) chord.score.events == [ 60 72 60 60 ]
      && map (e: e.value.velocity) chord.score.events == [ 0.7 (0.7 * 0.8) 0.7 0.7 ];
    time = result.value.at == input.value.at && result.value.duration == lib.third
      && chord.score.length == lib.third;
    identity = result.ref == input.ref && result.origin == input.origin && result.source == input.source;
    steps = result.steps == input.steps ++ map (s: s // { op = "performance"; })
      (trace chord input.ref).performancePath;
    untouched = filter (e: !selected e) base.events == filter (e: !selected e) chord.score.events;
    reorder = (compare chord reversed).rows == [] && trace chord input.ref == trace reversed input.ref;
    skipMidi = (perform { score = midi; steps = [ (on (_: throw "not a note") lift) ]; }).score == midi;
    empty = (play new []).score == new.score;
    duplicate = reject (play new [ lift (on (_: false) lift) ]).groups;
    missing = reject (trace chord target);
    invalid = (head broken.issues).code == "invalid-pitch" && (head broken.issues).id == "octave"
      && (head broken.issues).ref.path == [ "keys" "intro" "c" ];
    atomic = value broken == (ending broken).inherited && path broken == []
      && map (g: g.state) broken.groups == [ "blocked" "blocked" "blocked" ];
    unknownField = (head unsupported.issues).unknown == [ "duration" ] && reject unsupported.score;
    explicitThrow = (head throws.issues).code == "rule-failed" && reject throws.score;
    failClosed = reject broken.score && reject (compare broken takes.liftLast)
      && broken.after.issues == broken.issues;
    checkEmpty = (head (play new [ (on (_: false) (lift // { params = {}; })) ]).issues).code
      == "invalid-rule-parameters";
  };
  names = builtins.attrNames checks;
  failed = filter (name: !checks.${name}) names;
in if failed == [] then { passed = length names; inherit failed; }
   else throw "Failed performance score checks: ${builtins.toJSON failed}"
