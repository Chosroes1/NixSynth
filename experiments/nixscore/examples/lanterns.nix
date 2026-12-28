let
  inherit (import ./piece.nix) title bpm score;
  inherit (import ../edits.nix) resolve;
  edits = [ {
    ref = { path = [ "c" "high" ]; pattern = "lights"; event = "hit"; };
    set.params.pick = 0.4;
  } ];
in {
  inherit title bpm;
  before = resolve score [];
  after = resolve score edits;
}
