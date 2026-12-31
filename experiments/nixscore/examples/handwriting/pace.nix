# Footpath · Across the turn. Original study by ChatGPT (Codex).
{ lib, changes ? {}, instrument ? lib.instrument "reed" { decay = 3; attack = 0.012; } }:
let
  inherit (import ./identity.nix lib) project line note;
  inherit (lib) third;
in project ({
  id = "footpath-pace";
  title = "Footpath - Across the turn";
  bpm = 120;
  tracks.lead = {
    inherit instrument;
    score = with lib.pitches; line "walk" [
      (note C4 1) (note D4 1) (note E4 1)
      (lib.note "bridge" { pitch = G3; duration = 6; } 1)
      (note A4 1) (note G4 1)
      (note F4 third) (note E4 third) (note D4 third) (note E4 1)
      (note D4 1) (note E4 1) (note C4 2)
    ];
  };
} // changes)
