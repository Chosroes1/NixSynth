# Keep song.nix and the previous routing studies independently playable.
{ lib }:
let
  song = import ./song.nix { inherit lib; };
  enamel = import ../../dsp/enamel.nix {
    inherit lib;
    shape = x: 1.5 * x - 0.5 * x * x * x;
  };
  paint = note: if note.track == "glass"
    then note // (enamel.voice { pan = note.params.pan; }) else note;
in song // {
  id = "estuary-production";
  title = "Estuary · Enamel";
  score = lib.mapNotes "enamel" paint song.score;
  mix = args:
    let
      base = import ./tide.nix args;
      send = enamel.insert args.gain "wet" "colour";
    in base // {
      nodes = base.nodes // send.nodes // {
        return = base.nodes.return // { input = send.output; };
      };
    };
}
