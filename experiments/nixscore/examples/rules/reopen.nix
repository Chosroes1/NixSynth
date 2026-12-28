let
  inherit (import ./ensemble.nix) old new song catalog scope lighter ceiling hand summary;
  inherit (import ../../velocity-session.nix) watch capture save reopen refresh freeze retarget;
  steps = [ (watch scope lighter) ceiling ];
  initial = capture old steps;
  encoded = save { project = old; inherit catalog steps; };
  # Simulate a separately saved layer. No project code passes through JSON.
  saved = builtins.fromJSON encoded;
  load = project: session: reopen { inherit project session catalog; };
  args = { project = new; inherit catalog; session = saved; };
  expanded = refresh args "lighter";
  reused = song "reused" 0.9;
  conflict = load reused saved;
  intro = { path = [ "keys" "intro" "c" ]; inherit (scope) pattern event; };
  bridge = intro // { path = [ "keys" "bridge" "c" ]; };
  repaired = retarget reused saved "lighter" intro bridge;
  takes = {
    pending = load new saved;
    accepted = load new expanded;
    frozen = load new (freeze saved "lighter");
    manualFirst = load new (capture old [ hand lighter ceiling ]);
    manualLast = load new (capture old [ lighter ceiling hand ]);
    downstream = conflict;
    group = reopen { project = reused; session = saved; inherit catalog; policy = "group"; };
    recovered = load reused repaired;
  };
  describe = take: {
    inherit (take) issues pending;
    velocities = map (e: e.velocity) (summary take);
    groups = map (g: { inherit (g) id state upstream; }) take.groups;
  };
in {
  inherit initial encoded saved expanded load args intro bridge repaired reused takes;
  report = builtins.mapAttrs (_: describe) takes;
}
