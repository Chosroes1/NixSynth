let
  inherit (import ../../performance.nix) from run;
  catalog = import ./functions.nix;
  rule = from catalog;
  lift = rule "lift" "octave" { semitones = 12; };
  touch = rule "byPitch" "touch" { threshold = 72; factor = 0.8; };
  hand = rule "manual" "exception" { value = 0.5; };
  input = { pitch = 64; velocity = 0.9; };
  play = steps: run steps input;
in {
  inherit catalog rule lift touch hand input;
  paths = {
    liftFirst = play [ lift touch ];
    liftLast = play [ touch lift ];
    bypass = play [ (lift // { bypass = true; }) touch ];
    boundary = run [ lift touch ] (input // { pitch = 60; });
    manualFirst = play [ hand lift touch ];
    manualLast = play [ lift touch hand ];
  };
}
