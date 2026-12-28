let
  inherit (import ./ensemble.nix) old new song scope catalog lift touch hand rule target;
  inherit (import ../../performance-session.nix) watch save reopen refresh freeze retarget;
  inherit (import ../../performance-score.nix) on trace;
  inherit (import ../../performance.nix) values;
  octave = watch scope lift;
  # A second, independent group, and two alternatives for the affected note.
  unrelated = on (e: e.ref == target // { event = "hit-5"; }) hand;
  constantFactor = on (e: e.ref == target) (rule "soften" "noPitchRead" { factor = 0.8; });
  store = steps: save { project = old; inherit catalog steps; };
  encoded = store [ octave touch unrelated ];
  saved = builtins.fromJSON encoded;
  load = project: session: reopen { inherit project catalog session; };
  args = { project = new; inherit catalog; session = saved; };
  expanded = refresh args "octave";
  reused = song "reused" 0.9;
  intro = target // { path = [ "keys" "intro" "c" ]; };
  bridge = target // { path = [ "keys" "bridge" "c" ]; };
  repaired = retarget reused saved "octave" intro bridge;
  takes = {
    pending = load new saved;
    accepted = load new expanded;
    frozen = load new (freeze saved "octave");
    downstream = load reused saved;
    group = reopen (args // { project = reused; policy = "group"; });
    independentVelocity = load reused (builtins.fromJSON (store [ octave constantFactor unrelated ]));
    recovered = load reused repaired;
  };
  describe = take: {
    inherit (take) issues pending;
    fourths = map (e: values e.effective // { section = builtins.elemAt e.ref.path 1; })
      (builtins.filter (e: e.ref.event == "hit-4") take.after.events);
    fifth = values (trace take (target // { event = "hit-5"; })).effective;
    groups = map (g: { inherit (g) id state upstream; }) take.groups;
  };
in {
  inherit encoded saved load args expanded reused intro bridge repaired takes;
  report = builtins.mapAttrs (_: describe) takes;
}
