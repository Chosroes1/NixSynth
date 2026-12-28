# Three ways to express the same attacks and the same sixteenth-note gates.
let
  n = import ../compose.nix;
  inherit (n) line note rest eighth sixteenth;
  inherit (n.pitches) A4;
  hit = id: (note id A4 eighth) // { gate = sixteenth; };
in {
  literal = n.pattern "pulse" {
    length = 2;
    events = {
      start = { at = 0; duration = sixteenth; pitch = 69; velocity = 0.7; };
      echo = { at = 1; duration = sixteenth; pitch = 69; velocity = 0.7; };
    };
  };
  relative = line "pulse" [ (hit "start") (rest eighth) (hit "echo") (rest eighth) ];
  slots = n.rhythm "pulse" { text = "x.x."; pitch = A4; span = 2; };
}
