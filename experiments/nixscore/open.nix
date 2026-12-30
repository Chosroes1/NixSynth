# Load one trusted local Nix expression. Never interpolate paths into Nix code.
{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  path = if builtins.isString request then request else request.path;
  original = import ./load.nix path;
  load = args:
  let
    timed = import ./project-time.nix { inherit original path args; };
    source = timed.source;
    # Plain score.nix values can omit the optional track and instrument helpers.
    defaults = e: e // { value = {
      track = e.ref.pattern;
      engine = "pluck";
      velocity = 0.7;
    } // e.value // {
      params = { pick = 0.24; pan = 0; decay = 0.3; } // e.value.params;
    }; };
    events = map defaults source.score.events;
    rules = source.velocityRules or {};
    compute = rule: note:
      let
        v = rule.apply note;
        result = builtins.tryEval (
          if (builtins.isInt v || builtins.isFloat v) && v >= 0 && v <= 1
          then v else null
        );
      in if result.success then result.value else null;
    velocityColumn = _: rule: assert builtins.isFunction rule.apply; {
      inherit (rule) version;
      values = map (e: compute rule e.value) events;
    };
    routes = import ./dsp/routes.nix {
      inherit (source) bpm;
      rate = if builtins.isString request then 44100 else request.rate;
      tracks = map (e: e.value.track) events;
    };
    base = {
      inherit (source) title bpm;
      tools = builtins.attrNames (source.tools or {});
      id = source.id or path;
      score = source.score // { inherit events; };
      velocityRules = builtins.mapAttrs velocityColumn rules;
    } // timed.fields // (if source ? mix then { mix = source.mix routes; } else {});
    # A new manual input needs the actual Nix function, even for nonlinear rules.
    # Verify the visible project before using indices from the loaded snapshot.
    snapshot = builtins.hashString "sha256" (builtins.toJSON base);
    manualValue = row:
      let note = (builtins.elemAt events row.index).value;
      in compute rules.${row.name} (note // { inherit (row) velocity; });
  in if timed.issues != [] then { inherit (timed) issues; }
   # Reject excessive event lists before serializing the score and rule columns.
   else if args ? maxEvents && builtins.length events > args.maxEvents
   then throw "Streaming limited to ${toString args.maxEvents} events"
   else if builtins.isString request || !(request ? snapshot) then base // { inherit snapshot; }
   else if snapshot != request.snapshot then throw "Project changed on disk. Reload before changing rule inputs"
   else map manualValue request.inputs;
  args = if builtins.isString request then {} else request;
  # Reopening a stale overlay for repair checks the unedited source. Ordinary
  # drafts check the current source plus its already accepted marker edits.
  prior = load (if args ? patch then removeAttrs args [ "patch" "previous" ] else {});
in if args ? previous && prior ? issues then prior
   else if args ? previous && prior.snapshot != args.previous
   then throw "Project changed on disk. Reload before changing the timeline"
   else load args
