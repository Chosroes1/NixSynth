# Compare editing the source, an occurrence, a named variation, and a literal.
let
  s = import ../score.nix;
  inherit (import ../edits.nix) resolve;
  prototype = pitch: s.pattern "verse" {
    length = 4;
    events.hit = { at = 0; duration = 1; inherit pitch; params.pick = 0.215; };
  };
  accent = s.mapNotes "accent" (v: v // {
    pitch = v.pitch + 1;
    params = v.params // { pick = 0.4; };
  });
  # Explicit literal copied from the first variation, with its own identity.
  # Computing this inside run from the current source would still be live.
  literal = s.pattern "independent" {
    length = 4;
    events.copy = { at = 0; duration = 1; pitch = 70; params.pick = 0.4; };
  };
  run = pitch:
    let
      verse = prototype pitch;
      variation = accent verse;
      arrangement = s.sequence [
        (s.place "base" verse)
        (s.place "single" verse)
        (s.place "answer" variation)
        (s.place "return" variation)
        (s.place "copy" literal)
      ];
      result = resolve arrangement [ {
        ref = { path = [ "single" ]; pattern = "verse"; event = "hit"; };
        set.params.pick = 0.4;
      } ];
    in assert result.issues == []; map (e: {
      inherit (e) ref;
      inherit (e.effective) pitch;
      inherit (e.effective.params) pick;
      originPitch = e.origin.pitch;
      local = e.edit != null;
      transforms = map (step: step.label) (builtins.filter (step: step.op == "mapNotes") e.steps);
    }) result.events;
in {
  initial = run 69;
  changed = run 72;
}
