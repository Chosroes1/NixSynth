# Two edits agree on the old score. Only one keeps the new release.
let
  lib = import ../../compose.nix;
  inherit (lib.time) fraction;
  inherit (import ../../onset.nix) on session perform explain;
  inherit (import ./ensemble.nix) rule catalog;
  phrase = { gate ? fraction 3 8, swap ? false, token ? "first", key ? "bar" }:
    lib.project {
      id = "swing-reopen";
      title = "Swing · Reopen";
      bpm = 104;
      tracks.glass.score = lib.sequence [
        (lib.place key (lib.occurrence token (lib.pattern "pair" {
          length = 1;
          events = {
            x = { at = if swap then lib.eighth else 0; pitch = 69; duration = gate; };
            y = { at = if swap then 0 else lib.eighth; pitch = 76; duration = gate; };
          };
        })))
      ];
    };
  old = phrase {};
  longer = phrase { gate = lib.eighth; };
  swapped = phrase { swap = true; };
  target = { path = [ "glass" "bar" ]; pattern = "pair"; event = "y"; };
  weak = on (e: e.value.at == lib.eighth);
  move = name: weak (rule name "swing" { by = fraction 1 6; });
  keep = move "shiftKeepOff";
  fixed = weak (rule "setGate" "manual" { value = fraction 5 24; });
  store = steps: builtins.fromJSON (session.save { project = old; inherit steps catalog; });
  load = project: data: session.reopen { inherit project catalog; session = data; };
  saved = store [ keep ];
  hand = store [ (move "shift") fixed ];
  takes = {
    original = load old saved;
    originalFixed = load old hand;
    longer = load longer saved;
    longerFixed = load longer hand;
    follow = load swapped saved;
    reselect = perform { inherit (swapped) score; steps = [ keep ]; };
    blocked = load (phrase { token = "replacement"; }) hand;
  };
in {
  inherit phrase old longer swapped target keep fixed catalog store load saved hand takes;
  report = builtins.mapAttrs (_: take: {
    inherit (take) issues;
    members = (builtins.head take.groups).members;
    timing = (explain take target).timing;
  }) takes;
}
