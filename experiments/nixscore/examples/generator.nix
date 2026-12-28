# A four-beat pulse train. Keep a single event's attack softer across
# regeneration, comparing three different interpretations of "that hit".
let
  s = import ../score.nix;
  inherit (import ../edits.nix) resolve;
  inherit (builtins) div filter genList head;
  label = policy: ordinal: slot: at:
    if policy == "ordinal" then "hit-${toString (ordinal + 1)}"
    else if policy == "slot" then "slot-${toString slot}"
    else "beat-${toString at.num}/${toString at.den}";

  pulses = policy: { steps, count }:
    assert 0 < count && count <= steps;
    let
      generate = ordinal:
        let
          slot = div (ordinal * steps) count;
          at = s.time.fraction (4 * slot) steps;
        in {
          name = label policy ordinal slot at;
          value = {
            inherit at slot;
            number = ordinal + 1;
            duration = s.time.fraction 2 steps;
            pitch = 60;
            velocity = 0.8;
          };
        };
    in s.pattern "pulses" {
      length = 4;
      events = s.eventSet (genList generate count);
    };

  scenarios = {
    initial = { steps = 16; count = 5; };
    denser = { steps = 16; count = 7; };
    thinned = { steps = 16; count = 3; };
    finer = { steps = 32; count = 5; };
    finerAndDenser = { steps = 32; count = 7; };
    exactFifths = { steps = 20; count = 5; };
  };
  experiment = policy:
    let
      initial = pulses policy scenarios.initial;
      selected = head (filter (e: e.value.number == 4) initial.events);
      edit = { inherit (selected) ref; set.velocity = 0.35; };
      run = settings:
        let
          result = resolve (pulses policy settings) [ edit ];
          changed = filter (e: e.edit != null) result.events;
        in if result.issues != [] then { status = (head result.issues).code; }
           else {
             status = "matched";
             inherit (head changed) effective;
           };
    in {
      inherit (edit) ref;
      results = builtins.mapAttrs (_: run) scenarios;
    };
in {
  inherit scenarios;
  ordinal = experiment "ordinal";
  slot = experiment "slot";
  beat = experiment "beat";
}
