let
  lib = import ../../compose.nix;
  inherit (lib.time) fraction normalize;
  inherit (import ../../onset.nix) on from perform compare explain;
  catalog = import ./functions.nix;
  rule = from catalog;
  # Listen to the same pluck as in song.nix. Feed the glass part into the
  # existing feedback return so changes on this track also exercise its tail.
  base = (import ../estuary/song.nix { inherit lib; }) // {
    id = "estuary-swing";
    title = "Estuary · Swing";
    mix = args:
      let graph = import ../estuary/feedback.nix args;
      in graph // { nodes = graph.nodes // {
        send = graph.nodes.send // { input = args.tracks.glass; };
      }; };
  };
  path = [ "glass" "home" "1" ];
  target = { inherit path; pattern = "glass-dm-full"; event = "step-7"; };
  offbeat = e: e.ref.path == path && (normalize e.value.at).den == 2;
  swing = name: on offbeat (rule name "swing" { by = fraction 1 6; });
  steps = { original = []; A = [ (swing "shift") ]; B = [ (swing "shiftKeepOff") ]; };
  take = label: perform { inherit (base) score; steps = steps.${label}; };
in {
  inherit base catalog rule target offbeat swing steps take;
  report = {
    A = explain (take "A") target;
    B = explain (take "B") target;
    inherit (compare (take "original") (take "A")) changed;
  };
}
