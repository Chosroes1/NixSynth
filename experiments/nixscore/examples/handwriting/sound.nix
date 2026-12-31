# Footpath · After the turn. Original study by ChatGPT (Codex).
{ lib }: import ./pace.nix {
  inherit lib;
  instrument = lib.instrument "pluck" { attack = 0.012; decay = 3; release = 0.8; };
  changes = {
    ramps.ease = { from = 4; to = 8; bpm = 84; };
    mix = { tracks, rate, delay, gain, sum, ... }: {
      nodes = {
        tap = delay (builtins.div rate 2) tracks.lead;
        echo = gain 0.35 "tap";
        master = sum [ tracks.lead "echo" ];
      };
      output = "master";
    };
  };
}
