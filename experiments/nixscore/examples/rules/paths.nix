# Inspect the same original note in each take, without loading the editor.
let
  lib = import ../../compose.nix;
  project = options: import ./chain.nix ({ inherit lib; } // options);
  song = project {};
  target = builtins.filter (e: e.ref.path == [ "keys" "outro" "c" ]
    && e.ref.pattern == "pulses" && e.ref.event == "hit-4") song.score.events;
  event = assert builtins.length target == 1; builtins.head target;
  explain = rule: rule.explain event.value;
in {
  inherit (event) ref;
  softenThenCap = explain song.velocityRules.softenThenCap;
  capThenSoften = explain song.velocityRules.capThenSoften;
  changeFactor = explain (project { factor = 0.5; }).velocityRules.softenThenCap;
  bypassCap = explain (project { bypassCap = true; }).velocityRules.softenThenCap;
}
