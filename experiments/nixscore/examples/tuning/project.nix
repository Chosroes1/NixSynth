# Still Water, an original tuning study by ChatGPT (Codex).
{ lib, pure ? false }:
let
  inherit (lib) tuning note line rest occurrence instrument;
  inherit (tuning) hz cents ratio equal just scale;
  root = hz 440;
  third = if pure then just { base = root; ratios = [ [ 1 1 ] [ 5 4 ] [ 3 2 ] ]; } 1
          else equal { base = root; divisions = 12; } 4;
  quarter = equal { base = root; divisions = 24; };
  steps = scale { base = root; steps = [ 0 165 [ 5 4 ] [ 3 2 ] 925 ]; };
  voice = instrument "pluck" {
    harmonics = 1;
    attack = 0.018;
    decay = 4;
    release = 0.08;
  };
  tone = id: pitch: note id { inherit pitch; duration = lib.time.fraction 9 10; } 1;
in lib.project {
  id = "still-water";
  title = if pure then "Still Water - Just" else "Still Water - Equal";
  bpm = 60;
  tracks = {
    solo = {
      instrument = voice;
      score = occurrence "main" (line "intervals" [
        (tone "root" root)
        (tone "lift" (cents root 50))
        (tone "quarter" (quarter 1))
        (tone "step" (steps 1))
        (tone "third" third)
        (tone "pure" (ratio root 5 4))
        (tone "fifth" (steps 3))
        (rest 1)
        (note "pair" third 3)
      ]);
    };
    guide = {
      instrument = voice;
      score = occurrence "reference" (line "drone" [
        (rest 8) (note "steady" (hz 550) 3)
      ]);
    };
  };
  mix = { tracks, sum, ... }: {
    output = "both";
    nodes.both = sum [ tracks.guide tracks.solo ];
  };
}
