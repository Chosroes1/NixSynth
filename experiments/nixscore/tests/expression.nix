let
  lib = import ../compose.nix;
  inherit (lib) touch note line project stretch;
  inherit (lib.time) fraction;
  inherit (builtins) attrNames deepSeq filter head length tryEval;
  fails = value: !(tryEval (deepSeq value true)).success;
  tone = note "tone" {
    pitch = 60;
    touch = touch { hold = fraction 1 2; gain = [ [ 0 0 ] [ 1 1 ] ]; legato = "a"; };
  } 1;
  keys = spans: (project {
    id = "touch"; title = "Touch"; bpm = 60;
    tracks.keys = { score = stretch 3 (line "phrase" [ tone ]); sustainPedal = spans; };
  }).score;
  score = keys [ [ 0 1 ] [ 2 4 ] ];
  v = (head score.events).value;
  changed = gainCurve: (import ../edits.nix).resolve score [ {
    inherit (head score.events) ref;
    inherit gainCurve;
  } ];
  cleared = (head (changed null).events).effective;
  checks = {
    local = cleared.touch == v.touch // { gain = null; } && cleared.sustainPedal == v.sustainPedal;
    invalid = (head (changed [ [ 0 1 ] [ 0 0 ] ]).issues).code == "invalid-value";
    relative = v.duration == fraction 3 1 && v.touch.hold == fraction 1 2;
    absolute = v.sustainPedal.spans == map (map lib.time.normalize) [ [ 0 1 ] [ 2 4 ] ];
    defaults = (touch {}).gain == null && (touch {}).legato == null && (touch {}).hold == fraction 1 1;
    negative = fails (keys [ [ (-1) 1 ] ]);
    overlap = fails (keys [ [ 0 2 ] [ 1 3 ] ]);
    touching = fails (keys [ [ 0 2 ] [ 2 3 ] ]);
    open = fails (keys [ [ 0 ] ]);
    empty = fails (touch { legato = ""; });
    zero = fails (touch { hold = 0; });
    duplicate = fails (touch { gain = [ [ 0 1 ] [ 0 0.2 ] [ 1 0 ] ]; });
    end = fails (touch { gain = [ [ 0 0 ] [ 0.9 1 ] ]; });
    level = fails (touch { gain = [ [ 0 1.1 ] [ 1 1 ] ]; });
  };
  failed = filter (name: !checks.${name}) (attrNames checks);
in if failed == [] then { passed = length (attrNames checks); inherit failed; }
   else throw "Failed touch checks: ${builtins.toJSON failed}"
