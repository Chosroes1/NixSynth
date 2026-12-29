let
  lib = import ../compose.nix;
  inherit (lib) tuning line note chord;
  inherit (tuning) hz ratio cents equal just scale resolve;
  inherit (builtins) attrNames deepSeq elemAt filter genList head length;
  a = hz 440;
  f = p: (resolve p).frequencyHz;
  near = x: y: x - y < 1.0e-9 && y - x < 1.0e-9;
  fails = x: !(builtins.tryEval (deepSeq x true)).success;
  quarter = equal { base = 69; divisions = 24; };
  triad = just { base = a; ratios = [ [ 1 1 ] [ 5 4 ] [ 3 2 ] ]; };
  custom = steps: scale { base = a; inherit steps; };
  mixed = custom [ 0 150 [ 3 2 ] ];
  tritave = equal { base = a; period = [ 3 1 ]; divisions = 13; };
  phrase = line "unit" [ (chord { x = a; y = 69; } 1) (note "z" (triad 1) 1) ];
  repeated = lib.repeatNamed [ "one" "two" ] phrase;
  raised = lib.transpose 12 repeated;
  item = elemAt raised.events 5;
  shifted = lib.mapNotes "replace" (v: v // { pitch = cents 69 50; }) phrase;
  checks = {
    anchor = f a == 440 && (resolve a).pitch == 69;
    cents = near (f (cents a (-50))) 427.4740541075866;
    nested = f (ratio (cents 69 1200) 3 4) == 660;
    quarterTone = near (f (quarter 1)) 452.8929841231365 && (resolve (quarter 1)).pitch == 69.5;
    equalRange = builtins.all (i: near (resolve (quarter ((i - 69) * 2))).pitch i) (genList (i: i) 128);
    nonOctave = near (f (tritave 13)) 1320 && near (f (tritave (-13))) (440.0 / 3);
    just = map (i: f (triad i)) [ (-3) (-1) 0 1 2 3 4 ] == [ 220 330 440 550 660 880 1100 ];
    scale = near (f (mixed 1)) 479.82340237271336 && f (mixed (-1)) == 330;
    negativePeriod = f (mixed (-3)) == 220;
    unisons = (head phrase.events).ref != (elemAt phrase.events 1).ref
      && (head phrase.events).value.pitch == (elemAt phrase.events 1).value.pitch;
    identity = item.ref == { path = [ "two" ]; pattern = "unit"; event = "z"; }
      && item.ref == (elemAt repeated.events 5).ref;
    transpose = item.origin.frequencyHz == 550 && item.value.frequencyHz == 1100
      && item.value.pitchSource.base == item.origin.pitchSource;
    replacement = (head shifted.events).value.pitch == 69.5;
    stale = fails (lib.mapNotes "stale" (v: v // { pitch = 70; }) phrase);
    numeric = !((elemAt phrase.events 1).value ? pitchSource)
      && (elemAt raised.events 1).value.pitch == 81;
    invalid = builtins.all (p: fails (resolve p)) [
      (hz 0) (hz (-1)) (hz 7) (hz 13000) (hz "440")
      (ratio a 0 1) (ratio a 2 0) (ratio a 1.5 1) (cents a "1")
      (equal { base = a; divisions = 0; } 0) (quarter 0.5)
      (equal { base = a; divisions = 12; period = [ 1 1 ]; } 1)
      (custom [] 0) (custom [ 100 200 ] 0) (custom [ 0 100 100 ] 0)
      (custom [ 0 200 50 ] 1) (custom [ 0 [ 2 1 ] ] 0)
      (just { base = a; ratios = [ [ 1 1 ] 125 ]; } 0)
    ];
  };
  failed = filter (name: !checks.${name}) (attrNames checks);
in if failed == [] then { passed = length (attrNames checks); inherit failed; }
   else throw "Failed tuning checks: ${builtins.toJSON failed}"
