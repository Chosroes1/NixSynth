# After Rain. Original expression study by ChatGPT (Codex).
{ lib, swell ? true, join ? true, pedal ? true }:
let
  inherit (lib) note line rest touch occurrence instrument;
  inherit (lib.time) fraction;
  inherit (lib.pitches) D4 A4 B4 E5;
  connected = id: pitch: note id {
    inherit pitch;
    touch = touch { legato = if join then "breath" else null; };
  } 1;
  short = id: pitch: note id {
    inherit pitch;
    touch = touch { hold = fraction 1 2; };
  } 1;
in lib.project {
  id = "after-rain";
  title = "After Rain";
  timeline = {
    meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
    tempos.start = { position = 0; bpm = 120; };
    tempos.slow = { position = 1; bpm = 60; };
  };
  tracks = {
    wind = {
      instrument = instrument "reed" {
        attack = 0.002; decay = 5; release = 0.16; harmonics = 6;
      };
      score = occurrence "wind" (line "air" [
        (note "rise" {
          pitch = A4;
          touch = touch { gain = if swell then [ [ 0 0.1 ] [ 0.5 1 ] [ 1 0.35 ] ] else null; };
          pitchMotion = lib.tuning.motion { points = [ [ 0 (-50) ] [ 1 0 ] ]; };
        } 2)
        (connected "first" B4)
        (connected "crest" E5)
        (connected "last" A4)
        (rest 4)
      ]);
    };
    keys = {
      instrument = instrument "pluck" {
        attack = 0.006; decay = 4; release = 0.32; harmonics = 8;
      };
      score = occurrence "keys" (line "drops" [
        (rest 6)
        (short "left" D4)
        (short "right" A4)
        (short "again" D4)
      ]);
    } // (if pedal then { sustainPedal = [ [ 6 (fraction 19 2) ] ]; } else {});
  };
  mix = { tracks, sum, ... }: {
    output = "both";
    nodes.both = sum [ tracks.wind tracks.keys ];
  };
}
