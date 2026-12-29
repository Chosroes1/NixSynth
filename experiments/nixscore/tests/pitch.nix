let
  lib = import ../compose.nix;
  inherit (lib) tuning line chord occurrence;
  inherit (builtins) head elemAt filter attrNames length;
  review = import ../review.nix;
  root = tuning.hz 440;
  step = divisions: degree: tuning.equal { base = root; inherit divisions; } degree;
  phrase = source: occurrence "named" (line "unit" [ (chord {
    a = { pitch = source; pitchMotion = tuning.motion { vibrato = [ 5 10 ]; }; };
    b = root;
  } 1) ]);
  original = phrase (step 24 0);
  ref = (head original.events).ref;
  perform = score: edit: (review score [ {
    basis = { inherit ref; inherited = (head original.events).value; };
    mode = "follow";
    edit = { inherit ref; } // edit;
  } ]).after;
  apply = score: pitchEdit: perform score { inherit pitchEdit; };
  issue = result: (head result.issues).code;
  now = result: (head result.events).effective;
  moved = apply original { degrees = 1; };
  changed = phrase (step 12 2);
  checks = {
    sameKey = (now moved).pitch == 69.5 && (elemAt moved.events 1).effective.frequencyHz == 440;
    degrees = (now (apply (phrase (step 24 1)) { degrees = -1; })).frequencyHz == 440;
    cents = (now (apply changed { cents = 50; })).pitch == 71.5;
    fixed = (now (apply changed { hz = 432; })).frequencyHz == 432;
    inherited = (now moved).pitchMotion.vibrato == [ 5 10 ];
    clear = !((now (apply original { motion = null; })) ? pitchMotion);
    scale = issue (apply changed { degrees = 1; }) == "changed-scale";
    bounds = issue (apply original { cents = 9000; }) == "pitch-out-of-range";
    collision = issue (perform original { set.pitch = 70; pitchEdit.hz = 430; }) == "conflicting-pitch";
    invalid = issue (apply original { unknown = 0; }) == "invalid-value";
  };
  failed = filter (name: !checks.${name}) (attrNames checks);
in if failed == [] then { passed = length (attrNames checks); inherit failed; }
   else throw "Failed pitch checks: ${builtins.toJSON failed}"
