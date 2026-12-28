let
  inherit (builtins) head elemAt filter length all;
  inherit (import ../articulation.nix) session run define on perform trace explain compare;
  inherit (import ../examples/articulation/ensemble.nix) base rule a b pair target;
  inherit (import ../examples/articulation/reopen.nix)
    load store variant half accent manual intro bridge saved args takes;
  lib = import ../compose.nix;
  inherit (lib.time) fraction add less;
  third = fraction 1 3;
  twoThirds = fraction 2 3;
  sixth = fraction 1 6;
  quarter = fraction 1 4;
  reject = x: !(builtins.tryEval (builtins.deepSeq x true)).success;
  input = { pitch = 64; velocity = 0.9; duration = twoThirds; };
  set = d: rule "setGate" "set" { value = d; };
  patch = fields: define "custom" (_: _: fields) "custom" {};
  invalid = [ null false 0 (-1) 0.5 {} { num = 3; } { num = 1; den = 0; }
    { num = -1; den = 2; } { num = 1; den = -2; } { num = 2; den = 3; extra = 1; } ];
  high = define "shortHigh" (_: n: if n.pitch >= 72 then { duration = third; } else {}) "high" {};
  lift = rule "lift" "up" { semitones = 12; };
  play = steps: (run steps input).note;
  local = on (e: e.ref == target);
  study = steps: perform { inherit (base) score; inherit steps; };
  ending = take: (explain take target).output;
  selectShort = on (e: e.ref == target && less e.value.duration (fraction 1 2)) accent;
  original = study [ (local half) selectShort ];
  again = perform { inherit (original) score; steps = [ selectShort ]; };
  masked = swap: study ((pair swap).steps ++ [ manual ]);
  bad = study [
    (on (e: e.ref.event == "hit-4") (define "bad" (_: n: {
      duration = if n.occurrence == "first" then 0 else 1;
    }) "bad" {}))
    accent manual
  ];
  # Two unisons, a triplet and a final note spanning the next repetition.
  phrase = lib.line "triplet" [
    (lib.chord { x = 60; y = 60; } third)
    (lib.note "middle" 62 third)
    (lib.note "end" 60 third)
  ];
  score = lib.repeatNamed [ "a" "b" "c" ] phrase;
  ref = path: event: { path = [ path ]; pattern = "triplet"; inherit event; };
  change = path: event: on (e: e.ref == ref path event);
  long = perform { inherit score; steps = [
    (change "b" "x" half)
    (change "b" "end" (rule "scaleGate" "double" { factor = 2; }))
    (change "c" "end" (set 1))
  ]; };
  note = path: event: (trace long (ref path event)).effective;
  endAt = path: let n = note path "end"; in add n.at n.duration;
  gate = take: ref: (trace take ref).effective.duration;
  pre = target // { path = [ "keys" "pre" "c" ]; };
  conflict = layout: (head (load (variant layout) saved).issues).code;
  checks = {
    order = (ending a).duration == third && (ending b).duration == sixth;
    endpoints = (explain a target).timing == {
      at = fraction 41 4; originalOff = fraction 131 12; off = fraction 127 12;
    } && (explain b target).timing.off == fraction 125 12;
    noEndpoint = (explain takes.blocked target).timing.off == null
      && (explain (load (variant "gone") saved) intro).timing == null;
    onlyTarget = (compare a b).changed == [ target ] && length (compare a b).rows == 1;
    unchanged = (elemAt (explain a target).steps 1).status == "same-value";
    normalized = (play [ (set { num = 4; den = 6; }) ]) == input
      && (play [ (set 1) ]).duration == fraction 1 1;
    minimum = (play [ (set sixth) (rule "minimumGate" "min" { minimum = third; }) ]).duration == third;
    bypass = play [ (half // { bypass = true; }) ] == input;
    pitchFirst = play [ lift high accent ] == { pitch = 76; duration = third; velocity = 1; };
    pitchLast = play [ high lift accent ] == input // { pitch = 76; };
    velocityFirst = (play [ (rule "manual" "quiet" { value = 0.3; })
      (define "quiet" (_: n: if n.velocity < 0.5 then { duration = sixth; } else {}) "short" {})
    ]).duration == sixth;
    multi = play [ (patch { duration = 1; velocity = 0.8; pitch = 60; }) ]
      == { duration = fraction 1 1; velocity = 0.8; pitch = 60; };
    invalidInput = all (duration: reject (run [] (input // { inherit duration; }))) invalid;
    intermediate = all (duration: reject (play [ (patch { inherit duration; }) (set 1) ])) invalid;
    parameter = all (d: reject (set d)) invalid;
    locked = reject (play [ (patch { at = 1; }) ]) && reject (play [ (patch { length = 1; }) ]);
    invalidGroup = (head bad.issues).code == "invalid-duration" && (head bad.issues).ref == intro
      && (trace bad target).effective == (trace bad target).inherited && reject bad.score;
    select = (ending original).velocity == 0.9 && (ending again).velocity == 1;
    masked = (compare (masked false) (masked true)).unchanged == [ target ]
      && (ending (masked true)).duration == quarter;
    triplet = phrase.length == fraction 1 1 && long.score.length == fraction 3 1;
    onsets = map (e: e.value.at) long.score.events == map (e: e.value.at) score.events;
    origin = map (e: { inherit (e) ref origin; }) long.score.events
      == map (e: { inherit (e) ref origin; }) score.events;
    unison = (note "b" "x").duration == sixth && (note "b" "y").duration == third
      && (note "a" "x").duration == third && (note "c" "x").duration == third;
    overlap = endAt "b" == fraction 7 3 && (note "c" "x").at == fraction 2 1;
    beyond = endAt "c" == fraction 11 3 && (note "c" "end").duration == fraction 1 1;
    format = saved.format == "articulation-study-1" && reject ((import ../performance-session.nix).reopen args);
    recompute = gate takes.original intro == sixth && gate takes.pending intro == third;
    manual = gate takes.original target == quarter && gate takes.pending target == quarter;
    noDouble = (load base (builtins.fromJSON (session.encode args))).after == takes.pending.after;
    pending = takes.pending.pending == [ "half" ] && gate takes.pending pre == twoThirds
      && gate takes.accepted pre == third && takes.accepted.pending == [];
    exact = (head (load base (store [ (half // { mode = "exact"; }) ])).issues).code == "changed-snapshot";
    missing = conflict "gone" == "missing-target" && conflict "moved" == "moved";
    copy = conflict "copied" == "ambiguous-occurrence" && conflict "reused" == "reused-path";
    blocked = ending takes.blocked == null && reject takes.blocked.score
      && (elemAt takes.blocked.groups 1).upstream == [ "half" ];
    repaired = gate takes.recovered bridge == third && gate takes.recovered intro == twoThirds
      && ending takes.recovered == ending takes.pending;
  };
  failed = filter (name: !checks.${name}) (builtins.attrNames checks);
in if failed == [] then { passed = length (builtins.attrNames checks); inherit failed; }
   else throw "Failed articulation checks: ${builtins.toJSON failed}"
