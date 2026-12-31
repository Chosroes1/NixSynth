# Footpath · original study by ChatGPT (Codex).
{ lib }:
let
  inherit (import ./identity.nix lib) project line note;
  inherit (lib) eighth;
in project {
  id = "footpath";
  title = "Footpath";
  bpm = 108;
  tracks.lead.score = with lib.pitches; line "walk" [
    (note C4 1) (note D4 1) (note E4 1) (note G4 1)
    (note A4 eighth) (note F4 eighth) (note D4 1) (note C4 2)
  ];
}
