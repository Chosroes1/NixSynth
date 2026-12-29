# Evaluate the Nix clock independently. Export the probes for Python comparison.
let
  inherit (builtins) all attrNames elemAt filter genList head length map;
  inherit (import ../time.nix) fraction normalize subtract less;
  inherit (import ../timeline.nix) inspect;
  study = import ../examples/timeline/curves.nix { lib = import ../compose.nix; };
  base = study.timeline // { inherit (study) id; length = study.score.length; };
  take = inspect base;
  turns = inspect (base // {
    length = 20;
    tempos = builtins.listToAttrs (genList (i: {
      name = toString i;
      value = {
        position = fraction (i * 7) 3;
        bpm = elemAt [ 104 132 98 119 140 111 109 ] i;
      } // (if i == 6 then {} else { ramp = if builtins.elem i [ 0 2 4 ] then "seconds" else "q"; });
    }) 7);
  });
  pair = ramp: a: b: inspect (base // { tempos = {
    from = { position = 0; bpm = a; inherit ramp; };
    to = { position = 4; bpm = b; };
  }; });
  down = pair "q" 120 60;
  up = pair "q" 60 120;
  slow = pair "seconds" 120 60;
  fast = pair "seconds" 60 120;
  points = genList (i: fraction i 12) 157;
  close = a: b:
    let epsilon = fraction 1 100000000;
    in less (subtract a b) epsilon && less (subtract b a) epsilon;
  probes = state:
    let c = state.clock;
    in map (at: {
      inherit at;
      seconds = c.seconds at;
      frame = c.frame 44100 at;
      recovered = c.fromSeconds (c.seconds at);
      sampled = c.fromFrame 44100 (c.frame 44100 at);
    }) points;
  data = map (state: {
    inherit (state.report) speeds;
    rows = probes state;
  }) [ down up slow fast take turns (pair "q" 104 (fraction 104000001 1000000))
    (pair "seconds" 90 210) (pair "q" 300 10) (pair "q" 10 300) ];
  check = {
    logIntegral = close (down.clock.seconds 4) (fraction 2772588722 1000000000)
      && down.clock.seconds 4 == up.clock.seconds 4;
    timeIntegral = slow.clock.seconds 4 == fraction 8 3 && fast.clock.seconds 4 == fraction 8 3;
    halfway = slow.clock.seconds 2 != down.clock.seconds 2
      && fast.clock.seconds 2 != slow.clock.seconds 2;
    fixed = all (axis: let c = (pair axis 104 104).clock;
      in c.seconds 13 == fraction 15 2 && all (q: c.fromSeconds (c.seconds q) == q) points)
      [ "seconds" "q" ];
    halfEven = (pair "seconds" 120 120).clock.frame 44100 (fraction 1 44100) == 0
      && (pair "q" 120 120).clock.frame 44100 (fraction 3 44100) == 2;
    inverse = all (item: all (r: close r.at r.recovered) item.rows) data;
    edges = all (q: take.clock.fromSeconds (take.clock.seconds q) == normalize q) [ 0 4 8 11 12 ];
    frameInverse = all (r: take.clock.frame 44100 r.sampled == r.frame) (probes take);
    tail = subtract (take.clock.seconds 13) (take.clock.seconds 11) == normalize 1;
    invalid = (head (pair "bpm" 120 60).issues).code == "invalid-tempo"
      && (head (pair "q" 120 0).issues).code == "invalid-tempo";
    dangling = (head (inspect (base // {
      tempos.start = { position = 0; bpm = 120; ramp = "q"; };
    })).issues).code == "missing-ramp-end";
  };
  failed = filter (name: !check.${name}) (attrNames check);
in { inherit data;
     result = if failed == [] then { passed = length (attrNames check); inherit failed; }
              else throw "Failed ramp checks: ${builtins.toJSON failed}"; }
