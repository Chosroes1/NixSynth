let
  lib = import ../compose.nix;
  review = import ../review.nix;
  inherit (builtins) attrNames filter head length map;
  spelling = import ../examples/spelling.nix;
  performance = score:
    let sorted = builtins.sort (x: y: lib.time.less x.value.at y.value.at) score.events;
    in { inherit (score) length; notes = map (e: removeAttrs e.value [ "identity" ]) sorted; };
  rejects = value: !(builtins.tryEval (builtins.deepSeq value true)).success;
  trio = lib.line "line" [
    (lib.note "a" 60 lib.third)
    (lib.chord { b = 62; c = 62; } lib.third)
    (lib.rest lib.third)
  ];
  longLine = lib.line "long" (builtins.genList
    (i: lib.note "step-${toString i}" 60 lib.third) 12000);
  ids = s: map (e: e.ref.event) s.events;
  load = args: (import ../examples/revision/phrase.nix ({
    inherit lib; slots = 16; count = 5;
  } // args)).score;
  target = score: head (filter (e: e.value.identity.point.ordinal == 4) score.events);
  edit = mode: e: {
    inherit mode;
    basis = { inherit (e) ref; inherited = e.value; };
    edit = { inherit (e) ref; set.velocity = 0.35; };
  };
  resolve = rule: mode: args: review (load ({ inherit rule; } // args))
    [ (edit mode (target (load { inherit rule; }))) ];
  shift = args: resolve "ordinal" "follow" args;
  code = layout: (head (shift { inherit layout; }).checks).code;
  changed = r: filter (e: e.edit != null) r.after.events;
  dense = { slots = 32; count = 7; };
  locate = rule: (head (changed (resolve rule "follow" dense))).effective.identity.point;
  reused = shift { layout = "reused"; };
  copied = shift { layout = "copied"; };
  candidate = head (head reused.checks).candidates;
  original = load {};
  unmarked = lib.pattern "anon" { length = 4; events.x = { at = 0; pitch = 63; duration = 1; }; };
  anonymous = review (lib.transpose 2 unmarked) [ (edit "follow" (head unmarked.events)) ];
  bus = import ../dsp/bus.nix;
  route = import ../dsp/routes.nix { bpm = 120; rate = 44100; tracks = [ "x" ]; };
  insert = { id = "trim"; apply = route.gain 0.5; };
  patch = lib.project {
    id = "route"; title = "Route"; bpm = 120;
    tracks.x.score = trio;
    mix = args: bus.chain "bus" args.tracks.x [ insert ];
  };
  checks = {
    inlineBus = patch.mix route == {
      output = "bus.trim"; nodes."bus.trim" = { op = "gain"; amount = 0.5; input = "@x"; };
    };
    duplicateInsert = rejects (bus.chain "a" "@x" [ insert insert ]);
    pointNormalizes = (bus.point { num = 2; den = 6; } 0.2).at == lib.third;
    pitchNames = lib.pitches.C4 == 60 && lib.pitches.A4 == 69 && lib.pitches.G9 == 127;
    namedLine = spelling.literal == spelling.relative;
    rhythm = performance spelling.slots == performance spelling.literal;
    rhythmIds = ids spelling.slots == [ "slot-0" "slot-2" ];
    exactTriplet = trio.length == lib.time.normalize 1;
    longLine = longLine.length == lib.time.normalize 4000 && length longLine.events == 12000;
    unisons = ids trio == [ "a" "b" "c" ] && (builtins.elemAt trio.events 2).value.at == lib.third;
    invalidChar = rejects (lib.rhythm "r" { text = "x?"; pitch = 50; });
    emptyGrid = rejects (lib.rhythm "r" { text = ""; pitch = 50; });
    duplicateIds = rejects (lib.line "r" [ (lib.note "a" 60 1) (lib.note "a" 61 1) ]);
    zeroStep = rejects (lib.line "r" [ (lib.rest 0) ]);
    ordinal = locate "ordinal" == { ordinal = 4; slot = 13; at = lib.time.fraction 13 8; };
    slot = locate "slot" == { ordinal = 3; slot = 9; at = lib.time.fraction 9 8; };
    beat = locate "beat" == { ordinal = 5; slot = 18; at = lib.time.fraction 9 4; };
    exact = (head (resolve "ordinal" "exact" dense).checks).code == "changed-snapshot";
    insertion = code "inserted" == null;
    reorder = code "reordered" == null;
    removed = code "gone" == "missing-target";
    moved = code "moved" == "moved";
    replaced = code "replaced" == "reused-path";
    reused = code "reused" == "reused-path" && candidate.ref.path == [ "keys" "bridge" "c" ];
    copied = code "copied" == "ambiguous-occurrence" && length (head copied.checks).candidates == 2;
    noTransfer = changed reused == [] && changed copied == [];
    duplicateBlocked = changed (review original (builtins.genList (_: edit "follow" (target original)) 2)) == [];
    unmarked = (head anonymous.checks).code == "needs-review" && changed anonymous == [];
    inheritPitch = (head (changed (shift { pitch = 69; }))).effective.pitch == 69;
    gateIndependent = (head (lib.line "ring" [ ((lib.note "a" 60 1) // { gate = 2; }) ]).events).value.duration == lib.time.normalize 2;
  };
  failed = filter (k: !checks.${k}) (attrNames checks);
in if failed == [] then { passed = length (attrNames checks); inherit failed; }
   else throw "Failed composition checks: ${builtins.toJSON failed}"
