{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  inherit (import ../../articulation.nix) session;
  swap = request.swap or false;
  example = if request.example == "pair" then (import ./ensemble.nix).pair swap
    else if request.example == "estuary" then
      (import ./estuary.nix { lib = import ../../compose.nix; inherit swap; }).study
    else throw "Unknown articulation study";
  inherit (example) base catalog target;
  args = { project = base; inherit catalog; };
  take = if request ? session then session.reopen (args // { inherit (request) session; })
    else example.take;
  views = {
    session = builtins.fromJSON (session.save (args // { inherit (example) steps; }));
    render = {
      inherit (base) bpm;
      inherit target;
      inherit (take) after groups;
      mix = if base ? mix then base.mix (import ../../dsp/routes.nix {
        inherit (base) bpm;
        rate = request.rate;
        tracks = map (e: e.value.track) base.score.events;
      }) else null;
    };
  };
in views.${request.view}
