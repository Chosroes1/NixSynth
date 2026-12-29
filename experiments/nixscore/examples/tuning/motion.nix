# Silver Thread. Original pitch study by ChatGPT (Codex).
{ lib }:
let
  inherit (lib) tuning instrument line note occurrence rest;
  quarter = tuning.equal { base = tuning.hz 440; divisions = 24; };
  tone = id: degree: curve: note id {
    pitch = quarter degree;
    pitchMotion = tuning.motion curve;
  } 2;
  voice = instrument "pluck" {
    harmonics = 1;
    attack = 0.015;
    decay = 5;
    release = 0.2;
  };
in lib.project {
  id = "silver-thread";
  title = "Silver Thread";
  bpm = 60;
  tracks = {
    lead = {
      instrument = voice;
      score = occurrence "solo" (line "arc" [
        (tone "rise" 0 { points = [ [ 0 0 ] [ 1 100 ] ]; })
        (tone "turn" 2 { points = [ [ 0 0 ] [ 0.5 (-50) ] [ 1 0 ] ]; })
        (tone "air" 1 { vibrato = [ 5 18 ]; })
        (tone "return" 1 { points = [ [ 0 0 ] [ 1 (-50) ] ]; vibrato = [ 4 9 ]; })
      ]);
    };
    reference = {
      instrument = voice;
      score = occurrence "guide" (line "anchor" [
        (rest 6) (note "still" (tuning.hz 440) 2)
      ]);
    };
  };
  mix = { tracks, sum, ... }: {
    output = "both";
    nodes.both = sum [ tracks.lead tracks.reference ];
  };
}
