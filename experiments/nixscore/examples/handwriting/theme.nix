# Kite · only the crest needs a handwritten name.
{ lib }:
let
  inherit (import ./write.nix lib) line note;
  inherit (lib.pitches) D4 F4 G4 A4 C5;
  inherit (lib) eighth;
in line "arc" [
  (note D4 1) (note F4 eighth) (note A4 eighth)
  (lib.note "crest" C5 1) (note G4 1)
  (note F4 eighth) (note G4 eighth) (note A4 1)
  (note D4 2)
]
