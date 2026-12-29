let
  inherit (builtins) all head elemAt length filter;
  lib = import ../compose.nix;
  inherit (lib.time) fraction;
  inherit (import ../onset.nix) run define on perform explain compare trace session;
  inherit (import ../examples/onset/ensemble.nix) rule;
  inherit (import ../examples/onset/reopen.nix)
    phrase old longer target keep fixed catalog store load saved takes;
  reject = x: !(builtins.tryEval (builtins.deepSeq x true)).success;
  input = { pitch = 76; velocity = 0.7; at = lib.eighth; duration = fraction 3 8; };
  play = steps: (run steps input).note;
  shift = by: rule "shift" "move" { inherit by; };
  advance = shift (fraction (-1) 2);
  patch = attrs: define "custom" (_: _: attrs) "patch" {};
  half = rule "scaleGate" "half" { factor = lib.eighth; };
  invalid = [ null false 0.5 {} { num = 1; den = 0; } { num = 1; den = -1; }
    { num = 1; den = 2; extra = true; } ];
  weak = on (e: e.value.at == lib.eighth);
  mark = weak (rule "manual" "accent" { value = 1; });
  conditional = weak (define "accentIfWeak" (_: n:
    if n.at == lib.eighth then { velocity = 1; } else {}) "conditional" {});
  study = steps: perform { inherit (old) score; inherit steps; };
  first = study [ keep conditional mark ];
  again = perform { inherit (first) score; steps = [ mark ]; };
  later = study [ (on (_: true) (shift lib.eighth)) mark ];
  negative = study [ (on (_: true) advance) mark ];
  invalidBase = lib.pattern "bad" { length = 1;
    events.bad = input // { at = 1; }; };
  outside = perform { score = invalidBase; steps = []; };
  sound = t: (trace t target).effective;
  timing = t: (explain t target).timing.after;
  moved = phrase { key = "new"; };
  newTarget = target // { path = [ "glass" "new" ]; };
  repaired = session.retarget moved saved "swing" target newTarget;
  args = { project = longer; session = saved; inherit catalog; };
  conflict = t: (head t.issues).code;
  # A net shift of zero need not restore the original gate. A frozen
  # snapshot can also hide an invalid intermediate step on a shorter source.
  onY = on (e: e.ref == target);
  right = onY (shift (fraction 1 12));
  lock = ticks: onY (rule "shiftKeepOff" "lock" { by = fraction ticks 12; });
  roundTrip = store [ right (lock (-1)) ];
  frozen = store [ (onY (rule "setGate" "freeze" { value = fraction 11 24; })) ];
  retry = project: data: load project (builtins.fromJSON
    (session.encode { inherit project catalog; session = data; }));
  shorter = phrase { gate = fraction 1 12; };
  ordered = store [ (lock 1) fixed ];
  snapshot = store [ right fixed ];
  # Cross a bar line and exchange chronological order without changing identity.
  bar = lib.line "chord" [
    (lib.chord { a = 60; b = 60; } lib.eighth)
    (lib.note "c" 62 lib.eighth)
  ];
  score = lib.repeatNamed [ "one" "two" ] bar;
  ref = key: event: { path = [ key ]; pattern = "chord"; inherit event; };
  one = key: event: on (e: e.ref == ref key event);
  cross = perform { inherit score; steps = [
    (one "one" "a" (shift (fraction 4 3)))
    (one "two" "c" keep)
  ]; };
  note = key: event: (trace cross (ref key event)).effective;
  identity = map (e: { inherit (e) ref origin; });
  checks = {
    roundTripOld = timing (load old roundTrip) == timing (load old frozen)
      && (timing (load old roundTrip)).off == fraction 23 24;
    roundTripLonger = (timing (retry longer roundTrip)).off == fraction 13 12
      && (timing (retry longer frozen)).off == fraction 23 24;
    hiddenFailure = timing (load old ordered) == timing (load old snapshot)
      && conflict (load shorter ordered) == "invalid-duration"
      && (head (load shorter ordered).issues).id == "lock"
      && (load shorter snapshot).issues == [];
    keepDuration = play [ (shift (fraction 1 6)) ] == input // { at = fraction 2 3; };
    keepOff = play [ keep ] == input // { at = fraction 2 3; duration = fraction 5 24; };
    order = (play [ keep half ]).duration == fraction 5 48
      && (play [ half keep ]).duration == fraction 1 48;
    earlier = (play [ advance ]).at == lib.time.zero
      && (play [ (rule "shiftKeepOff" "early" { by = fraction (-1) 2; }) ]).duration == fraction 7 8;
    multi = play [ (patch { at = 0; pitch = 64; velocity = 1; duration = 1; }) ]
      == { at = lib.time.zero; pitch = 64; velocity = 1; duration = fraction 1 1; };
    bypass = play [ (keep // { bypass = true; }) ] == input;
    normalized = (play [ (patch { at = { num = 2; den = 4; }; }) ]) == input;
    parameters = all (by: reject (shift by)) invalid;
    invalidInput = all (at: reject (run [] (input // { inherit at; }))) (invalid ++ [ (-1) ]);
    invalidStep = all (at: reject (play [ (patch { inherit at; }) (shift 2) ])) (invalid ++ [ (-1) ]);
    locked = reject (play [ (patch { off = 1; }) ])
      && reject ((import ../articulation.nix).run [ keep ] input);
    expired = all (by: reject (play [ (rule "shiftKeepOff" "bad" { inherit by; }) fixed ]))
      [ input.duration lib.eighth ];
    snapshot = (sound first).velocity == 1 && (elemAt (explain first target).steps 1).status == "no-write";
    nextRound = (head again.groups).members == [] && (sound again).at == fraction 2 3;
    path = (head (trace first target).onsetPath).writes == [ "at" "duration" ]
      && (head (trace first target).onsetPath).input == input;
    zero = (sound (study [ (weak advance) ])).at == lib.time.zero;
    negative = conflict negative == "invalid-onset" && (sound negative).at == lib.eighth;
    end = conflict later == "onset-outside-score" && (head later.issues).ref == target
      && (head later.after.events).effective.at == lib.time.zero
      && (elemAt later.groups 1).upstream == [ "move" ] && reject later.score;
    inputBound = conflict outside == "input-outside-score" && reject outside.score;
    beyond = (timing (study [ (weak (shift (fraction 1 6))) ])).off == fraction 25 24;
    unison = (note "one" "a").at == fraction 4 3 && (note "one" "b").at == lib.time.zero
      && (note "two" "a").at == fraction 1 1;
    crossing = cross.score.length == fraction 2 1 && (note "two" "c").at == fraction 5 3
      && (note "two" "c").duration == fraction 1 3 && identity cross.score.events == identity score.events;
    format = saved.format == "onset-study-1" && reject ((import ../articulation.nix).session.reopen args);
    same = (compare takes.original takes.originalFixed).unchanged == [ target ];
    newGate = (compare takes.longer takes.longerFixed).changed == [ target ]
      && (timing takes.longer).off == fraction 1 1 && (timing takes.longerFixed).off == fraction 7 8;
    follow = (sound takes.follow).at == fraction 1 6 && (sound takes.reselect).at == lib.time.zero
      && (head (head takes.reselect.groups).members).event == "x";
    exact = conflict (load longer (store [ (keep // { mode = "exact"; }) ])) == "changed-snapshot";
    noDouble = (load longer (builtins.fromJSON (session.encode args))).after == takes.longer.after;
    blocked = conflict takes.blocked == "reused-path" && timing takes.blocked == null
      && (elemAt takes.blocked.groups 1).upstream == [ "swing" ] && reject takes.blocked.score;
    shorter = conflict (load (phrase { gate = fraction 1 6; }) saved) == "invalid-duration";
    moved = conflict (load moved saved) == "moved"
      && (explain (load moved saved) target).timing.before == null
      && (trace (load moved repaired) newTarget).effective.at == fraction 2 3;
    stale = conflict (session.reopen (args // {
      catalog = catalog // { shiftKeepOff = catalog.shiftKeepOff // { version = 2; }; };
    })) == "changed-onset-rule";
  };
  failed = filter (name: !checks.${name}) (builtins.attrNames checks);
in if failed == [] then { passed = length (builtins.attrNames checks); inherit failed; }
   else throw "Failed onset checks: ${builtins.toJSON failed}"
