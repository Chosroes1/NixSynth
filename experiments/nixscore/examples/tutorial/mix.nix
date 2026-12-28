{ lib }:
let
  trio = import ./arrangement.nix { inherit lib; };
  point = at: value: { at = lib.time.normalize at; inherit value; };
in trio // {
  id = "brook-mix";
  title = "Brook · Echo";
  mix = { tracks, rate, bpm, sum, gain, delay, ... }:
    let
      halfBeat = builtins.floor (rate * 30.0 / bpm + 0.5);
      level = {
        mode = "linear";
        points = [ (point 0 0.05) (point 4 0.4) (point 8 0.1) ];
      };
    in {
      nodes = {
        dry = sum [ tracks.lead tracks.bass "hats" ];
        hats = gain 0.45 tracks.hat;
        tap = delay halfBeat tracks.lead;
        wet = gain level "tap";
        master = sum [ "dry" "wet" ];
      };
      output = "master";
    };
}
