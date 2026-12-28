# CLI requests carry only study names, view names and data. The two trusted
# projects below provide all executable functions.
{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  inherit (import ../../performance-session.nix) save reopen;
  inherit (import ../../performance-score.nix) trace;
  inherit (import ../../performance.nix) values;
  inherit (import ./ensemble.nix) old new lift touch hand play;
  swap = request.swap or false;
  pair = rec {
    inherit (import ./ensemble.nix) catalog target;
    source = old;
    base = new;
    steps = (if swap then [ touch lift ] else [ lift touch ])
      ++ (if request.example == "masked" then [ hand ] else []);
    take = play new steps;
  };
  example = if builtins.elem request.example [ "pair" "masked" ] then pair
    else if request.example == "estuary" then
      (import ./estuary.nix { lib = import ../../compose.nix; inherit swap; }).study
    else throw "Unknown performance study";
  inherit (example) base catalog target;
  load = session: reopen { project = base; inherit session catalog; };
  result = if request ? session then load request.session else example.take;
  compact = {
    inherit (result) issues;
    notes = map (e: values e.effective) result.after.events;
  };
  describe = e: { inherit (e) ref performancePath; };
  views = {
    inherit compact;
    savedFamily = (import ./reopen.nix).saved;
    session = builtins.fromJSON (save {
      project = example.source or base;
      inherit catalog;
      inherit (example) steps;
    });
    batch = map (session:
      let take = load session;
      in { inherit (take) issues; events = map (e: describe e // values e.effective) take.after.events; })
      request.sessions;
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
