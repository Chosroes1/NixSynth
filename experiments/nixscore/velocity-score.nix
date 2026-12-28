# Compatibility adapter for the scalar velocity experiment.
let
  inherit (import ./velocity.nix) run;
  rules = import ./rule-score.nix {
    op = "velocity";
    read = n: n.velocity;
    apply = step: note:
      let result = run [ step ] note;
          attempt = builtins.tryEval result.velocity;
      in if !attempt.success then { issue.code = "invalid-rule-velocity"; }
         else {
           note = note // { velocity = attempt.value; };
           entry = builtins.head result.path;
         };
  };
in rules // {
  compare = a: b:
    let result = rules.compare a b;
    in builtins.seq result { inherit (result) rows changed; sameVelocity = result.unchanged; };
}
