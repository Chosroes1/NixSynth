# Kite · original study by ChatGPT (Codex).
{ lib }:
let
  inherit (import ./write.nix lib) project line note;
  inherit (lib.pitches) D4 F4 G4 A4 C5;
  inherit (lib) eighth;
in project {
  id = "kite-sketch";
  title = "Kite";
  bpm = 108;
  tracks.lead.score = line "arc" [
    (note D4 1) (note F4 eighth) (note A4 eighth)
    (note C5 1) (note G4 1)
    (note F4 eighth) (note G4 eighth) (note A4 1)
    (note D4 2)
  ];
}
