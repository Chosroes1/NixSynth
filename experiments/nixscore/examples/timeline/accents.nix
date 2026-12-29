# Original rhythm study by ChatGPT (Codex). Nested groups name the accents.
{ lib }:
let
  inherit (builtins) concatMap genList listToAttrs;
  inherit (lib.time) fraction;
  alternate = listToAttrs (genList (i: {
    name = "turn-${toString i}";
    value = { bar = i + 7; denominator = 4; groups = if i == 0 then [ 1 1 1 ] else [ 1 1 ]; };
  }) 2);
  phrase = m:
    let
      name = "bar-${toString m.bar}";
      pulse = path: strong: group:
        let
          id = "${path}-${toString group.beat}";
          accent = strong && group.beat == 1 && !(group ? offset);
          pitch = if accent then lib.pitches.C4 else
            if group.beat == 1 then lib.pitches.E4 else lib.pitches.G4;
        in if group ? children then concatMap (pulse id accent) group.children
           else [ ((lib.note id pitch group.span) // {
             velocity = if accent then 0.88 else if group.beat == 1 then 0.68 else 0.45;
           }) ];
    in lib.place name (lib.occurrence name
      (lib.line "accents" (concatMap (pulse "hit" true) m.beats)));
in lib.project {
  id = "cut-and-count";
  title = "Cut and Count";
  timeline = {
    meters = alternate // {
      start = { bar = 0; pickup = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
      cut = { q = fraction 5 2; denominator = 4; groups = [ 1 1 1 ]; };
      brief = { bar = 3; short = fraction 3 2; denominator = 8; groups = [ 3 3 ]; };
      seven = { bar = 5; denominator = 8; groups = [ 2 2 3 ]; };
      eleven = { bar = 6; denominator = 8; groups = [ [ 3 2 ] [ 3 3 ] ]; };
    };
    tempos.start = { position = 0; bpm = 120; };
  };
  tracks = grid: { keys.score = lib.sequence (map phrase (grid.slices (fraction 47 2))); };
}
