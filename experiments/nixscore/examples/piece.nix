# A short original study. The first pluck of the third pass is the A/B target.
let
  s = import ../score.nix;
  tick = n: s.time.fraction n 12;
  note = start: gate: pitch: velocity: {
    at = tick start;
    duration = tick gate;
    inherit pitch velocity;
  };
  voice = name: params: events: s.pattern name {
    length = 4;
    events = builtins.mapAttrs (_: v: v // { inherit params; }) events;
  };
  lights = voice "lights" { pick = 0.215; pan = 0.18; decay = 0.34; } {
    hit   = note  0  4 69 0.95;
    spark = note  9  3 76 0.58;
    skip  = note 15  6 71 0.70;
    turn  = note 24  5 73 0.72;
    end   = note 34  7 66 0.63;
  };
  wood = voice "wood" { pick = 0.34; pan = -0.20; decay = 0.24; } {
    low   = note  6  9 50 0.72;
    fifth = note 18  4 57 0.48;
    bass  = note 27 10 54 0.65;
    echo  = note 39  3 61 0.36;
  };
  bar = s.par [ (s.place "high" lights) (s.place "low" wood) ];
  # Vary the response, keeping the start of every bar available for comparison.
  answer = s.mapNotes "answer" (v:
    if v.pitch == 66 then v // { pitch = 68; } else v) bar;
  score = s.sequence [
    (s.place "a" bar)
    (s.place "b" answer)
    (s.place "c" bar)
    (s.place "d" (s.mapNotes "close" (v:
      if v.pitch == 66 then v // { pitch = 62; } else v) bar))
  ];
in {
  title = "Lanterns";
  bpm = 108;
  inherit score;
}
