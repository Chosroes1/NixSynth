# Original rhythm study by ChatGPT (Codex). The group number names each pulse.
{ lib }:
lib.project {
  id = "group-pulses";
  title = "Group Pulses";
  timeline = {
    meters.start = { bar = 1; denominator = 8; groups = [ 2 2 3 ]; };
    tempos.start = { position = 0; bpm = 104; };
  };
  tracks = grid: {
    keys.score = lib.sequence (builtins.genList (i:
      let
        bar = grid.measure (i + 1);
        name = "bar-${toString bar.bar}";
        pulse = g: (lib.note "hit-${toString g.beat}"
          (if g.beat == 1 then lib.pitches.C4 else lib.pitches.G4) g.span)
          // { gate = lib.eighth; velocity = if g.beat == 1 then 0.85 else 0.5; };
      in lib.place name (lib.occurrence name (lib.line "pulses" (map pulse bar.beats)))
    ) 4);
  };
}
