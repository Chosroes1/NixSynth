# First Ferry. Original study by ChatGPT (Codex).
{ lib }:
with lib.pitches;
let
  inherit (import ./identity.nix lib) project note line;
  inherit (lib) eighth third rest place sequence instrument;

  call = high: line "call" [
    (rest eighth) (note E4 eighth) (note A4 1) (note C5 eighth) (note B4 eighth) (note A4 1)
    (note G4 eighth) (note A4 eighth) (note C5 1) (lib.note "signal" high 1) (note D5 eighth) (note C5 eighth)
  ];

  reply = line "reply" [
    (note D5 1) (note A4 eighth) (note F4 eighth) (note E4 eighth) (note F4 eighth) (note A4 1)
    (note B4 1) (note Gs4 eighth) (note B4 eighth) (note E4 1) (rest 1)
  ];
  turn = line "turn" [
    (note D5 1) (note F5 eighth) (note E5 eighth) (note D5 1) (note A4 1)
    (note B4 1) (note D5 third) (note E5 third) (note D5 third) (note G4 1) (note B4 1)
  ];
  crossing = line "crossing" [
    (note C5 2) (note G5 1) (note E5 eighth) (note D5 eighth)
    (note B4 1) (rest eighth) (note G4 eighth) (note D5 1) (note B4 1)
    (note C5 eighth) (note E5 eighth) (note A5 1) (note G5 eighth) (note E5 eighth) (note C5 1)
    (note B4 1) (note Gs4 1) (note E4 1) (rest 1)
  ];
  landing = line "landing" [
    (note B4 1) (note Gs4 eighth) (note E4 eighth) (note B4 1) (note Gs4 1)
    (lib.note "home" A4 3) (rest 1)
  ];
  level = amount: lib.mapNotes "level" (n: n // { velocity = n.velocity * amount; });
  melody = sequence [
    (place "out" (call E5)) (place "reply" reply)
    (place "again" (level 1.08 (call E5))) (place "turn" turn)
    (place "crossing" (level 1.14 crossing))
    (place "return" (level 0.82 (call (lib.tuning.cents E5 25))))
    (place "landing" (level 0.72 landing))
  ];

  # One progression, two ways to play each bar.
  backing = play: ending:
    let
      am = play A2 E3 C4 E4;
      f = play F2 C3 A3 E4;
      dm = play D3 A3 C4 F4;
      e7 = play E2 B2 Gs3 D4;
      g = play G2 D3 B3 F4;
      c = play C3 G3 C4 E4;
    in sequence [
      (place "out" am) (place "wake" f) (place "reply" dm) (place "wait" e7)
      (place "again" am) (place "wave" f) (place "turn" dm) (place "lift" g)
      (place "crossing" c) (place "drift" g) (place "rise" am) (place "rest" e7)
      (place "return" (level 0.78 am)) (place "shore" f) (place "landing" e7) (place "home" (level 0.7 ending))
    ];
  pulse = root: fifth: low: high: line "pulse" [
    (note root 2) (rest eighth) ((note fifth 1) // { velocity = 0.53; }) (rest eighth)
  ];
  ripple = root: fifth: low: high: line "ripple" [
    (rest eighth) (note low eighth) (note high 1)
    (lib.chord { bottom = low; top = high; } eighth) (rest eighth)
    ((note fifth eighth) // { velocity = 0.42; }) (rest eighth)
  ];
in project {
  id = "first-ferry";
  title = "First Ferry";
  bpm = 104;
  ramps = {
    lift = { from = 24; to = 32; bpm = 116; };
    settle = { from = 44; to = 48; bpm = 104; axis = "seconds"; };
    slow = { from = 56; to = 64; bpm = 72; };
  };
  tracks = {
    lead = {
      instrument = instrument "reed" { attack = 0.024; decay = 2.4; harmonics = 7; pan = 0.12; };
      score = melody;
    };
    strings = {
      instrument = instrument "pluck" { pick = 0.34; decay = 0.52; release = 0.38; pan = -0.38; };
      score = backing ripple (line "close" [
        (lib.chord { low = E3; middle = C4; top = E4; } 4)
      ]);
    };
    bass = {
      instrument = instrument "table" {
        cycle = [ 0 0.85 1 0.45 0 (-0.45) (-1) (-0.85) ];
        attack = 0.018; decay = 1.6; release = 0.24;
      };
      score = backing pulse (line "close" [ (note A2 4) ]);
    };
  };
  mix = { tracks, rate, gain, delay, sum, ... }: {
    nodes = {
      tap = delay (builtins.div rate 3) tracks.lead;
      echo = gain 0.16 "tap";
      strings = gain 0.46 tracks.strings;
      bass = gain 0.72 tracks.bass;
      blend = sum [ tracks.lead "echo" "strings" "bass" ];
      master = gain 2.4 "blend";
    };
    output = "master";
  };
}
