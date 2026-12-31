# Kite · one phrase, four pitch choices. Original by ChatGPT (Codex).
{ lib }:
let
  inherit (import ./identity.nix lib) project line note;
  inherit (lib) pitches place sequence;
  inherit (lib.tuning) cents ratio;
  arc = keys:
    let inherit (keys) A4 Cs5 E5 Gs5;
    in line "arc" [
      (note A4 1) (lib.note "third" Cs5 1)
      (note E5 1) (note Gs5 1)
    ];

  root = pitches.A4;
  lifted = pitches // { Cs5 = cents pitches.Cs5 25; };
  pure = pitches // {
    Cs5 = ratio root 5 4;
    E5 = ratio root 3 2;
    Gs5 = ratio root 15 8;
  };
  custom = pitches // {
    Cs5 = cents root 350;
    E5 = ratio root 3 2;
    Gs5 = cents root 1050;
  };
in project {
  id = "kite-colors";
  title = "Kite - Four colors";
  bpm = 60;
  tracks.lead = {
    instrument = lib.instrument "pluck" { harmonics = 1; attack = 0.018; decay = 4; release = 0.08; };
    score = sequence [
      (place "plain" (arc pitches))
      (place "lifted" (arc lifted))
      (place "pure" (arc pure))
      (place "custom" (arc custom))
    ];
  };
}
