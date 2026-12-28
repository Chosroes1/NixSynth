{ lib }:
let
  inherit (lib) place occurrence sequence transpose;
  inherit (lib.pitches) D2 A2;
  motif = import ./motif.nix { inherit lib; };
  bass = lib.pattern "roots" {
    length = 4;
    events = {
      root = { at = 0; pitch = D2; duration = 1; velocity = 0.64; };
      fifth = { at = 2; pitch = A2; duration = lib.eighth; velocity = 0.48; };
    };
  };
  hat = lib.rhythm "ticks" {
    text = "..x...o...x...o.";
    pitch = 78;
    span = 4;
    rule = "slot";
  };
  play = name: phrase: place name (occurrence name phrase);
  three = shift: phrase: sequence [
    (play "a" phrase)
    (play "b" (transpose shift phrase))
    (play "c" phrase)
  ];
in lib.project {
  id = "brook-trio";
  title = "Brook · Trio";
  bpm = 100;
  tracks = {
    lead = {
      score = three 5 motif;
      instrument = lib.instrument "pluck" { harmonics = 18; decay = 0.55; pan = -0.18; };
    };
    bass = {
      score = three 5 bass;
      instrument = lib.instrument "reed" { harmonics = 6; attack = 0.02; decay = 0.8; };
    };
    hat = {
      score = three 0 hat;
      instrument = lib.instrument "hat" { decay = 0.042; release = 0.08; pan = 0.3; };
    };
  };
}
