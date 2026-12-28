{ lib }:
let
  inherit (lib) note rest chord third eighth;
  inherit (lib.pitches) D4 F4 A4 E5;
in lib.line "brook" [
  (note "step" D4 third)
  (note "lift" F4 third)
  (note "crest" A4 third)
  ((chord {
    low = D4;
    high = { pitch = A4; duration = eighth; velocity = 0.46; };
  } 1) // { velocity = 0.62; })
  (rest eighth)
  (lib.located __curPos ((note "drop" E5 (lib.time.fraction 3 2)) // {
    gate = eighth;
    velocity = 0.76;
  }))
]
