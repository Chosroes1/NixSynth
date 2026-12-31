# Kite · first bar, twice. Original study by ChatGPT (Codex).
{ lib }:
let
  inherit (import ./identity.nix lib) project line note;
  inherit (lib) eighth place sequence transpose;
  inherit (lib.pitches) D4 F4 G4 A4 C5;
  arc = line "arc" [
    (note D4 1) (note F4 eighth) (note A4 eighth)
    (lib.note "crest" C5 1) (note G4 1)
  ];
in project {
  id = "kite-anchors";
  title = "Kite - Two arcs";
  bpm = 108;
  tracks.lead.score = sequence [
    (place "a" arc)
    (place "b" (transpose 5 arc))
  ];
}
