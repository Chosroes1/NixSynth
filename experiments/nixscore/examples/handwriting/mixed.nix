{ lib }:
let inherit (import ./write.nix lib) project;
in project {
  id = "kite-mixed";
  title = "Kite";
  bpm = 108;
  tracks.lead.score = import ./theme.nix { inherit lib; };
}
