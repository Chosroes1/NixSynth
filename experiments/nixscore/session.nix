# Local edit layer for the Lanterns study. An empty list restores the original.
{ input }:
let
  inherit (import ./examples/piece.nix) title bpm score;
  inherit (import ./edits.nix) resolve;
  edits = builtins.fromJSON (builtins.readFile input);
in {
  inherit title bpm;
  before = resolve score [];
  after = resolve score edits;
}
