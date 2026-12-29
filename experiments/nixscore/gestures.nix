# Evaluate just the selected instance, starting from its audible draft.
args:
let
  request = if args ? input then builtins.fromJSON (builtins.readFile args.input) else args;
  inherit (request) ref note length;
  inherit (import ./onset.nix) on perform explain;
  catalog = import ./note-timing.nix;
  step = i:
    let
      inherit (builtins.elemAt request.actions i) name amount;
      spec = catalog.${name};
    in on (_: true) {
      inherit name;
      id = toString (i + 1);
      inherit (spec) valid apply;
      params = if name == "setGate" then { value = amount; } else { by = amount; };
    };
  take = perform {
    score = { inherit length; events = [ { inherit ref; value = note; } ]; };
    steps = builtins.genList step (builtins.length request.actions);
  };
  report = explain take ref;
in { inherit (report) timing output steps issues; }
