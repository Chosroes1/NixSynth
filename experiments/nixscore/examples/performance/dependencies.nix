# Diagnostic counterexample only. No output of this file can become a score.
# The known octave operation writes pitch; its failed group leaves that field
# unknown on the otherwise unambiguous outro note.
let
  inherit (import ./reopen.nix) takes;
  inherit (import ./ensemble.nix) target touch rule;
  inherit (import ../../performance-score.nix) trace;
  inherit (import ../../performance.nix) values;
  current = values (trace takes.downstream target).inherited;
  repaired = (builtins.head (trace takes.recovered target).performancePath).output;
  soften = rule "soften" "independent" { factor = 0.8; };
  unknown = [ "pitch" ];

  # Forcing a missing field can show demand on this run. Even a successful
  # deepSeq cannot prove independence: the tested closure can catch a throw.
  probe = f:
    let
      input = current // { pitch = throw "octave unresolved"; };
      patch = f input;
      attempt = builtins.tryEval (builtins.deepSeq patch patch);
    in if attempt.success then attempt.value else null;

  # In the second experiment the wrapper always passes just the declared
  # arguments, even on the repaired score. No inference from arbitrary Nix.
  inspect = inputs: f:
    let
      mask = builtins.listToAttrs (map (name: { inherit name; value = true; }) inputs);
      call = note: f (builtins.intersectAttrs mask note);
      missing = builtins.filter (name: builtins.elem name unknown) inputs;
    in {
      inherit inputs missing;
      probed = probe f;
      projected = if missing == [] then call current else null;
      afterRepair = call repaired;
    };
  fallback = n:
    let result = builtins.tryEval n.pitch;
    in if result.success then touch.apply touch.params n else { velocity = 0.25; };
in assert (builtins.elemAt takes.downstream.groups 1).state == "blocked";
   assert (builtins.elemAt takes.independentVelocity.groups 1).state == "blocked";
   {
     byPitch = inspect [ "pitch" "velocity" ] (touch.apply touch.params);
     independent = inspect [ "velocity" ] (soften.apply soften.params);
     catchesError = inspect [ "pitch" "velocity" ] fallback;
   }
