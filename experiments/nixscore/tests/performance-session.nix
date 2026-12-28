let
  inherit (builtins) head tail elemAt length filter fromJSON;
  inherit (import ../performance-session.nix) save encode capture reopen refresh retarget;
  inherit (import ../examples/performance/ensemble.nix) old new song target catalog lift touch play steps;
  inherit (import ../examples/performance/reopen.nix)
    saved load args expanded reused intro bridge repaired takes report;
  inherit (import ../performance-score.nix) trace explain;
  why = import ../examples/performance/why.nix;
  deps = import ../examples/performance/dependencies.nix;
  statuses = name: map (s: s.status) why.${name}.steps;
  reject = x: !(builtins.tryEval (builtins.deepSeq x true)).success;
  edit = f: saved // { steps = [ (f (head saved.steps)) ] ++ tail saved.steps; };
  update = attrs: edit (s: s // attrs);
  problem = take: (head take.issues).code;
  pitches = name: map (e: e.pitch) report.${name}.fourths;
  ending = take: (trace take target).effective;
  variant = layout: load (song layout 0.9) saved;
  original = fromJSON (save { project = old; inherit catalog steps; });
  shifted = new // { score = (import ../score.nix).transpose (-5) new.score; };
  invalid = update { params.semitones = 64; };
  revised = catalog // { lift = catalog.lift // { version = 2; }; };
  moved = retarget reused saved "octave" intro bridge;
  newConflict = args // { catalog = catalog // { lift = catalog.lift // {
    apply = p: n: { pitch = if n.occurrence == "new" then 200 else n.pitch + p.semitones; };
  }; }; };
  unversioned = removeAttrs lift [ "version" ];
  checks = {
    readsPitch = deps.byPitch.missing == [ "pitch" ] && deps.byPitch.probed == null
      && deps.byPitch.projected == null;
    readsVelocity = deps.independent.missing == [] && deps.independent.projected.velocity == 0.9 * 0.8
      && deps.independent.projected == deps.independent.afterRepair;
    catches = deps.catchesError.probed.velocity == 0.25 && deps.catchesError.projected == null
      && deps.catchesError.probed != deps.catchesError.afterRepair;
    absentOrUnchanged = statuses "skipped" == [ "changed" "not-selected" ]
      && statuses "unchanged" == [ "no-write" "changed" ]
      && why.skipped.output == why.unchanged.output;
    writes = statuses "bypassed" == [ "bypassed" "no-write" ] && statuses "same" == [ "same-value" ]
      && (head why.same.steps).entry.writes == [ "pitch" ];
    pendingMember = (head why.pending.steps).status == "pending" && why.pending.output.pitch == 64
      && (head why.accepted.steps).status == "changed" && why.accepted.output.pitch == 76;
    explainBlocked = why.blocked.output == null && (elemAt why.blocked.steps 1).upstream == [ "octave" ]
      && (head why.blocked.issues).ref == intro;
    explainReplacement = why.reused.present && why.reused.output == null
      && (head why.reused.steps).candidates == [ bridge ] && why.repaired.output.pitch == 76;
    explainMissing = !why.missing.present && why.missing.input == null && why.missing.output == null
      && (head why.missing.issues).code == "missing-target";
    unknown = reject (explain takes.pending bridge);
    format = original.format == "performance-study-1" && original == capture old steps;
    saveReopen = (load new original).after == (play new steps).after;
    noDouble = (load new (fromJSON (encode args))).score == takes.pending.score
      && (ending takes.pending).pitch == 76;
    evidence = (head (head expanded.steps).members).inherited.velocity == 0.8
      && (elemAt (head expanded.steps).members 2).inherited.velocity == 0.9
      && fromJSON (encode (args // { session = expanded; })) == expanded;
    fixed = (load new original).pending == [] && takes.pending.pending == [ "octave" ]
      && pitches "pending" == [ 64 76 76 ];
    accept = pitches "accepted" == [ 76 76 76 ] && takes.accepted.pending == []
      && reject (refresh (args // { session = expanded; }) "octave");
    frozen = takes.frozen.pending == [] && takes.frozen.after == takes.pending.after;
    pendingConflict = (reopen newConflict).issues == [] && reject (refresh newConflict "octave");
    follow = (ending (load shifted saved)).pitch == 71 && (ending (load shifted saved)).velocity == 0.9;
    exact = problem (load new (update { mode = "exact"; })) == "changed-snapshot";
    remove = problem (variant "gone") == "missing-target";
    move = problem (variant "moved") == "moved";
    copy = problem (variant "copied") == "ambiguous-occurrence";
    reordered = (variant "reordered").issues == [] && (ending (variant "reordered")).pitch == 76;
    reusedPath = problem takes.downstream == "reused-path"
      && (head (head (head takes.downstream.reviews).checks).candidates).ref == bridge;
    blocked = map (g: g.state) takes.downstream.groups == [ "blocked" "blocked" "active" ]
      && (elemAt takes.downstream.groups 1).upstream == [ "octave" ]
      && pitches "downstream" == [ 64 64 64 ] && report.downstream.fifth.velocity == 0.5;
    conservative = (elemAt takes.independentVelocity.groups 1).state == "blocked"
      && (elemAt takes.independentVelocity.groups 1).id == "noPitchRead";
    group = (elemAt takes.group.groups 1).state == "active"
      && (head (trace takes.group target).performancePath).writes == [];
    conflictBarrier = reject takes.downstream.score && reject takes.group.score
      && takes.group.after.issues != [] && reject (encode (args // { project = reused; }))
      && reject (refresh (args // { project = reused; }) "octave");
    retarget = moved == repaired && takes.recovered.issues == [] && pitches "recovered" == [ 64 76 76 ]
      && (head (head takes.recovered.reviews).added).ref == intro;
    invalidRetarget = reject (retarget reused saved "octave" intro target)
      && reject (retarget reused saved "octave" intro (bridge // { event = "hit-3"; }));
    bypass = (ending (load new (update { bypass = true; }))).pitch == 64
      && problem (load reused (update { bypass = true; })) == "reused-path";
    validation = problem (load new (update { params.semitones = "12"; bypass = true; }))
      == "invalid-rule-parameters";
    outOfRange = problem (load new invalid) == "invalid-pitch" && reject (load new invalid).score;
    missing = problem (reopen (args // { catalog = removeAttrs catalog [ "lift" ]; }))
      == "missing-performance-rule";
    revision = problem (reopen (args // { catalog = revised; })) == "changed-performance-rule";
    catalogMismatch = reject (save { project = old; inherit catalog;
      steps = [ (lift // { apply = _: _: { pitch = 50; }; }) touch ]; });
    unversioned = (play old [ unversioned ]).issues == [] && reject (capture old [ unversioned ]);
    duplicate = problem (load new (edit (s: s // { members = s.members ++ s.members; }))) == "duplicate-edit";
    duplicateStep = reject (load new (saved // { steps = saved.steps ++ saved.steps; })).after;
    unexpected = reject (load new (update { apply = "arbitrary"; })).after;
    badSource = reject (load new (saved // { project = "another"; })).after;
    otherFormat = reject (load new (import ../examples/rules/reopen.nix).saved).after
      && reject ((import ../examples/rules/reopen.nix).load new saved).after;
  };
  names = builtins.attrNames checks;
  failed = filter (name: !checks.${name}) names;
in if failed == [] then { passed = length names; inherit failed; }
   else throw "Failed performance session checks: ${builtins.toJSON failed}"
