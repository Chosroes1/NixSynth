# Off-line probe. Only data crosses the JSON boundary.
{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  inherit (import ../../velocity-session.nix) save reopen;
  inherit (import ../../velocity-score.nix) trace;
  lib = import ../../compose.nix;
  inherit (import ./ensemble.nix) old new lighter ceiling hand play;
  pair = rec {
    base = new;
    source = old;
    catalog = import ./functions.nix;
    target = { path = [ "keys" "outro" "c" ]; pattern = "pulses"; event = "hit-4"; };
    steps = if request.example == "manual" then
      (if request.swap or false then [ hand lighter ceiling ] else [ lighter ceiling hand ])
      else if request.swap or false then [ ceiling lighter ] else [ lighter ceiling ];
    take = play new steps;
  };
  example = if builtins.elem request.example [ "pair" "manual" ] then pair
    else if request.example == "estuary" then
      (import ./estuary.nix { inherit lib; swap = request.swap or false; }).study
    else throw "Unknown study";
  inherit (example) base catalog target;
  session = builtins.fromJSON (save {
    project = example.source or base;
    inherit catalog;
    inherit (example) steps;
  });
  load = layer: reopen { project = base; inherit catalog; session = layer; };
  result = if request ? session then load request.session
    else example.take;
  compact = {
    inherit (result) issues;
    velocities = map (e: e.effective.velocity) result.after.events;
  };
  describe = e: { inherit (e) ref velocityPath; };
  views = {
    inherit session compact;
    batch = map (layer:
      let take = load layer;
      in { inherit (take) issues; events = map describe take.after.events; }) request.sessions;
    focused = compact // { event = describe (trace result target); };
    paths = compact // { events = map describe result.after.events; };
    render = {
      inherit (base) bpm;
      inherit target;
      inherit (result) after groups;
      mix = if base ? mix then base.mix (import ../../dsp/routes.nix {
        inherit (base) bpm;
        rate = request.rate;
        tracks = map (e: e.value.track) base.score.events;
      }) else null;
    };
  };
in views.${request.view}
