{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  inherit (import ../../onset.nix) session;
  inherit (import ./ensemble.nix) base catalog steps take target;
  args = { project = base; inherit catalog; };
  result = if request ? session then session.reopen (args // { inherit (request) session; })
    else take request.version;
  views = {
    session = builtins.fromJSON (session.save (args // { steps = steps.${request.version}; }));
    render = {
      inherit target;
      inherit (base) bpm title;
      inherit (result) after groups;
      mix = base.mix (import ../../dsp/routes.nix {
        inherit (base) bpm;
        inherit (request) rate;
        tracks = map (e: e.value.track) base.score.events;
      });
    };
  };
in views.${request.view}
