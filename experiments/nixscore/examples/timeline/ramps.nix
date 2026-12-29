# Midpoint approximations. Over four quarters the BPM changes linearly
# either in score position or in wall time. Use four steps for comparison.
let
  inherit (import ../../time.nix) add multiply fraction zero;
  inherit (import ../../timeline.nix) inspect;
  inherit (import ./sketch.nix) base;
  ramp = byTime: start: end:
    let
      steps = builtins.genList (i:
        let
          bpm = add start (multiply (end - start) (fraction (2*i + 1) 8));
          # A linear-in-seconds ramp has mean BPM (start + end) / 2.
          span = if byTime then multiply bpm (fraction 2 (start + end)) else 1;
          position = if i == 0 then zero else (builtins.elemAt steps (i - 1)).stop;
        in { inherit position bpm; stop = add position span; }
      ) 4;
      tempos = builtins.listToAttrs (builtins.genList (i: {
        name = "step-${toString i}";
        value = removeAttrs (builtins.elemAt steps i) [ "stop" ];
      }) 4) // { final = { position = 4; bpm = end; }; };
      t = inspect (base // { inherit tempos; });
    in assert (builtins.elemAt steps 3).stop == fraction 4 1;
      { inherit (t.report) speeds; seconds = t.clock.seconds 4; halfway = t.clock.seconds 2; };
  compare = start: end: {
    byPosition = ramp false start end;
    byTime = ramp true start end;
  };
in { slower = compare 120 60; faster = compare 60 120; }
