# Kite · two statements and a quieter return. Original by ChatGPT (Codex).
{ lib }:
let
  inherit (import ./write.nix lib) project note line;
  inherit (lib) chord rest eighth third instrument place sequence transpose;
  inherit (lib.pitches) D3 F3 A3 C4;
  theme = import ./theme.nix { inherit lib; };
  sway = root: fifth: line "sway" [
    (chord { low = root; high = fifth; } 1)
    (rest eighth) (note fifth eighth)
    (note root third) (note fifth third) (note (root + 12) third)
    (rest 1)
  ];
  bass = sequence [
    (place "open" (sway D3 A3))
    (place "close" (sway F3 C4))
  ];
  arrange = phrase: sequence [
    (place "a" phrase)
    (place "b" (transpose 5 phrase))
    (place "return" (lib.mapNotes "soft" (n: n // { velocity = n.velocity * 0.7; }) phrase))
  ];
in project {
  id = "kite-song";
  title = "Kite - Return";
  bpm = 108;
  tempos.ease = { position = 16; bpm = 108; ramp = "q"; };
  tempos.land = { position = 22; bpm = 84; };
  tracks.lead = {
    score = arrange theme;
    instrument = instrument "reed" { attack = 0.022; decay = 1.5; pan = 0.15; };
  };
  tracks.bass = {
    score = arrange bass;
    instrument = instrument "pluck" { decay = 0.8; pan = -0.22; };
  };
  mix = { tracks, gain, sum, delay, ... }: {
    nodes = {
      echo = delay 11025 tracks.lead;
      air = gain 0.2 "echo";
      bed = gain 0.65 tracks.bass;
      master = sum [ tracks.lead "air" "bed" ];
    };
    output = "master";
  };
}
