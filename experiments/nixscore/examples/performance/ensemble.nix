let
  inherit (import ../rules/ensemble.nix) old new song scope fourth;
  chain = import ./chain.nix;
  inherit (import ../../performance.nix) values;
  inherit (import ../../performance-score.nix) on perform trace compare;
  target = { path = [ "keys" "outro" "c" ]; inherit (scope) pattern event; };
  ending = e: e.ref == target;
  pair = e: fourth e && builtins.elem e.value.occurrence [ "first" "last" ];
  lift = on ending chain.lift;
  touch = on ending chain.touch;
  hand = on ending chain.hand;
  soften = chain.rule "soften" "high" { factor = 0.8; };
  high = on (e: e.value.pitch >= 72) soften;
  play = project: steps: perform { inherit (project) score; inherit steps; };
  study = play new;
  steps = [ lift touch ];
  takes = {
    liftFirst = study steps;
    liftLast = study [ touch lift ];
    bypass = study [ (lift // { bypass = true; }) touch ];
    originalPitch = study [ lift high ];
    # Start a second pass to make membership depend on the transformed score.
    reselect = perform { inherit (takes.originalPitch) score; steps = [ high ]; };
    manualFirst = study [ hand lift touch ];
    manualLast = study [ lift touch hand ];
    masked = study [ touch lift hand ];
    overlap = study [ (on pair lift) touch ];
    reversed = study [ touch (on pair lift) ];
  };
  describe = take:
    let e = trace take target;
    in values e.effective // {
      steps = map (s: { inherit (s) id writes bypass; }) e.performancePath;
      members = map (g: builtins.length g.members) take.groups;
    };
in {
  inherit old new song scope fourth target lift touch hand high pair play steps takes;
  inherit (chain) catalog rule;
  report = builtins.mapAttrs (_: describe) takes;
  path = (trace takes.liftFirst target).performancePath;
  comparisons = {
    order = compare takes.overlap takes.reversed;
    masked = compare takes.manualLast takes.masked;
    selection = compare takes.originalPitch takes.liftLast;
  };
}
