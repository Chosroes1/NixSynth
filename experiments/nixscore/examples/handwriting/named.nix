# Kite · original study by ChatGPT (Codex).
{ lib }:
let
  inherit (lib) note line eighth;
  inherit (lib.pitches) D4 F4 G4 A4 C5;
in lib.project {
  id = "kite-named";
  title = "Kite";
  bpm = 108;
  tracks.lead.score = line "arc" [
    (note "lift" D4 1) (note "turn" F4 eighth) (note "reach" A4 eighth)
    (note "crest" C5 1) (note "drift" G4 1)
    (note "dip" F4 eighth) (note "catch" G4 eighth) (note "float" A4 1)
    (note "land" D4 2)
  ];
}
