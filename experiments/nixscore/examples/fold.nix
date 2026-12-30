# Paper Fold · original miniature by ChatGPT (Codex).
{ lib, extra ? false, middle ? lib.pitches.Fs4 }:
let
  inherit (lib) chord instrument line note occurrence place rest sequence;
  inherit (lib.pitches) D4 E4 Fs4 G4 A4 B4 Cs5 D5 E5;
  inherit (lib.time) fraction;
  halfBeat = fraction 1 2;
  block = line "crease" [
    ((chord ({ low = D4; color = middle; high = A4; }
      // (if extra then { tint = E4; } else {})) 2) // { velocity = 0.42; })
    ((chord { root = E4; third = G4; fifth = B4; } 2) // { velocity = 0.34; })
  ];
  answer = line "wing" [
    (rest halfBeat)
    (note "lift" A4 halfBeat)
    (note "turn" Cs5 halfBeat)
    (note "tip" E5 halfBeat)
    (rest halfBeat)
    (note "fall" D5 1)
    (rest halfBeat)
  ];
  twice = phrase: sequence (map (id: place id (occurrence id phrase)) [ "a" "b" ]);
in (lib.project {
  id = "paper-fold";
  title = "Paper Fold";
  bpm = 96;
  tracks = {
    keys = {
      instrument = instrument "pluck" { pan = -0.25; decay = 2.5; release = 0.28; };
      score = twice block;
    };
    air = {
      instrument = instrument "reed" { attack = 0.04; pan = 0.25; harmonics = 4; release = 0.12; };
      score = lib.mapNotes "soft" (n: n // { velocity = 0.22; }) (twice answer);
    };
  };
}) // {
  velocityRules.shade = { version = 1; apply = n: n.velocity * 0.65; };
}
