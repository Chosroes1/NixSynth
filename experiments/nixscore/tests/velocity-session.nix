let
  inherit (builtins) head tail elemAt filter length map;
  inherit (import ../velocity-session.nix) capture save encode reopen refresh retarget;
  inherit (import ../examples/rules/ensemble.nix) old new song catalog lighter ceiling hand summary;
  inherit (import ../examples/rules/reopen.nix) initial saved expanded load args intro bridge
    repaired reused takes;
  reject = x: !(builtins.tryEval (builtins.deepSeq x true)).success;
  roundtrip = x: builtins.fromJSON (builtins.toJSON x);
  editFirst = f: saved // { steps = [ (f (head saved.steps)) ] ++ tail saved.steps; };
  values = take: map (e: builtins.floor (100 * e.velocity + 0.5)) (summary take);
  problem = take: (head take.issues).code;
  states = take: map (g: g.state) take.groups;
  variants = layout: load (song layout 0.9) saved;
  other = catalog': reopen (args // { catalog = catalog'; });
  revision = other (catalog // { soften = catalog.soften // { version = 2; }; });
  exact = capture old [ (lighter // { mode = "exact"; }) ceiling ];
  repeated = capture old [ lighter (lighter // { id = "second"; params.factor = 0.5; }) ];
  swapped = saved // { steps = tail saved.steps ++ [ (head saved.steps) ]; };
  bypass = editFirst (s: s // { bypass = true; });
  invalid = editFirst (s: s // { params.factor = 1.2; });
  invalidNew = args // { catalog = catalog // { soften = catalog.soften // {
    apply = p: n: if n.occurrence == "new" then 1.1 else p.factor * n.velocity;
  }; }; };
  # A chain of dependencies via partial intersections. The final disjoint
  # member must remain inspectable even when the first three groups block.
  on = (import ../velocity-score.nix).on;
  named = key: e: e.value.occurrence == "last" && e.ref.event == key;
  link = on (e: named "hit-3" e || named "hit-4" e) ceiling;
  third = on (named "hit-3") hand;
  fifth = on (named "hit-5") (lighter // { id = "alone"; });
  cascade = load reused (capture old [ lighter link third fifth ]);
  checks = {
    reload = initial == saved && takes.pending.after == (load new (roundtrip saved)).after;
    checkedSave = builtins.fromJSON (save { project = old; inherit catalog; steps = [ lighter ceiling ]; })
      == capture old [ lighter ceiling ];
    differentFunction = reject (save { project = old; inherit catalog;
      steps = [ (lighter // { apply = _: _: 0.1; }) hand ]; });
    corruptedEvidence = reject (load new (editFirst (s: s // { members = [
      ((head s.members) // { inherited = removeAttrs (head s.members).inherited [ "at" ]; })
    ]; }))).after;
    evidence = (head (head expanded.steps).members).inherited.velocity == 0.8;
    resave = builtins.fromJSON (encode args) == saved
      && builtins.fromJSON (encode (args // { session = expanded; })) == expanded;
    cannotSaveConflict = reject (encode (args // { project = reused; }));
    firstTwo = values takes.pending == [ 90 72 60 ] && takes.pending.pending == [ "lighter" ];
    beforeRefresh = (head (head takes.pending.reviews).added).ref.path == [ "keys" "pre" "c" ];
    accept = values takes.accepted == [ 72 72 60 ] && takes.accepted.pending == [];
    freeze = takes.frozen.pending == [] && takes.frozen.after == takes.pending.after;
    noDoubleAccept = reject (refresh (args // { session = expanded; }) "lighter");
    previewFails = (reopen invalidNew).issues == [] && reject (refresh invalidNew "lighter");
    manual = values takes.manualFirst == [ 90 72 40 ] && values takes.manualLast == [ 90 72 50 ];
    removeManual = let withHand = capture old [ hand lighter ceiling ];
      in values (load new (withHand // { steps = tail withHand.steps; })) == [ 90 72 60 ];
    reverse = values (load new (roundtrip swapped)) == [ 90 72 48 ];
    independent = values (load new (roundtrip repeated)) == [ 90 36 36 ];
    changeParam = values (load new (editFirst (s: s // { params.factor = 0.5; }))) == [ 90 45 45 ];
    bypass = values (load new bypass) == [ 90 90 60 ] && problem (load reused bypass) == "reused-path";
    moved = problem (variants "moved") == "moved";
    copied = problem (variants "copied") == "ambiguous-occurrence";
    deleted = problem (variants "gone") == "missing-target";
    reorder = (variants "reordered").issues == [] && values (variants "reordered") == [ 60 72 ];
    exact = problem (load new exact) == "changed-snapshot";
    trackChanged = let changed = new // { score = new.score // { events = map (e:
        if e.ref == intro then e // { value = e.value // { track = "another"; }; } else e)
        new.score.events; }; };
      in problem (load changed saved) == "outside-selection";
    conflict = problem takes.downstream == "reused-path" &&
      (head (head (head takes.downstream.reviews).checks).candidates).ref == bridge;
    neitherPlayable = reject takes.group.score && reject takes.downstream.score
      && takes.group.after.issues != [] && takes.downstream.after.issues != [];
    local = states takes.group == [ "blocked" "active" ] && values takes.group == [ 90 90 60 ];
    downstream = states takes.downstream == [ "blocked" "blocked" ]
      && values takes.downstream == [ 90 90 90 ];
    transitive = states cascade == [ "blocked" "blocked" "blocked" "active" ]
      && (elemAt cascade.groups 2).upstream == [ "ceiling" ];
    blockedRefresh = reject (refresh (args // { project = reused; }) "lighter");
    retarget = takes.recovered.issues == [] && values takes.recovered == [ 90 72 60 ]
      && (head (head takes.recovered.reviews).added).ref == intro;
    duplicateRetarget = reject (retarget reused repaired "lighter" bridge
      (intro // { path = [ "keys" "outro" "c" ]; }));
    invalidScope = reject (retarget reused saved "lighter" intro (bridge // { event = "hit-3"; }));
    missing = problem (other (removeAttrs catalog [ "soften" ])) == "missing-velocity-rule";
    changed = problem revision == "changed-velocity-rule";
    invalidParams = problem (load new invalid) == "invalid-rule-parameters" && reject (load new invalid).score;
    invalidShape = problem (load new (editFirst (s: s // { params.factor = false; })))
      == "invalid-rule-parameters";
    unknownFields = reject (load new (editFirst (s: s // { source = "untrusted"; }))).after;
    wrongProject = reject (load new (saved // { project = "wrong"; })).after;
    wrongFormat = reject (load new (saved // { format = "nixscore-rules-3"; })).after;
    duplicateStep = reject (load new (saved // { steps = saved.steps ++ saved.steps; })).after;
    duplicateMember = problem (load new (editFirst (s: s // { members = s.members ++ s.members; })))
      == "duplicate-edit";
  };
  names = builtins.attrNames checks;
  failed = filter (name: !checks.${name}) names;
in if failed == [] then { passed = length names; inherit failed; }
   else throw "Failed session checks: ${builtins.toJSON failed}"
