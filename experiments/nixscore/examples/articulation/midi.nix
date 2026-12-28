# Recompute physical endpoints after the gate change, using the original tempo map.
{ input }:
let
  selected = (builtins.fromJSON (builtins.readFile input)).selected;
  inherit (import ../../articulation.nix) perform on;
  inherit (import ./ensemble.nix) rule;
  lift = e: if e.value.kind != "note" then e else
    let value = e.value // { velocity = e.value.velocity / 127.0; };
    in { inherit (e) ref; inherit value; origin = value; steps = []; };
  restore = e: if e.value.kind != "note" then e else {
    inherit (e) ref;
    value = e.value // { velocity = builtins.floor (e.value.velocity * 127 + 0.5); };
  };
  half = rule "scaleGate" "half" { factor = { num = 1; den = 2; }; };
  chosen = e: selected.${builtins.head e.ref.path}.${e.ref.event} or false;
  transform = score:
    let take = perform {
      score = score // { events = map lift score.events; };
      steps = [ (on chosen half) ];
    };
    in { inherit (score) length; events = map restore take.score.events; };
in import ../../midi.nix { inherit input transform; }
