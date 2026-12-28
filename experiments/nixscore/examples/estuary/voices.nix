{ lib }:
let
  inherit (lib) note line rest rhythm chord eighth quarter half;
  inherit (lib.pitches) D4 E4 F4 G4 A4 B4 C5 Cs5 D5 E5 F5 G5 A5;
  q = lib.time.fraction;
  silent = lib.pattern "silence" { length = 4; };
  level = amount: lib.mapNotes "level" (v: v // { velocity = v.velocity * amount; });
  n = id: key: ticks: (note id key (q ticks 4)) // {
    gate = q (ticks * 4 - 1) 16;
    velocity = if ticks >= 4 then 0.72 else 0.58;
  };
  gap = ticks: rest (q ticks 4);
  # Durations are in sixteenths. A named motif is shared between sections.
  calls = {
    curve = line "curve" [
      (gap 2) (n "lift" A4 3) (n "tip" E5 1) (n "land" D5 6) (n "wake" F5 2) (n "fall" E5 2)
    ];
    bend = line "bend" [
      (n "land" D5 5) (n "skip" A4 1) (n "low" F4 4) (gap 2) (n "arc" A4 3) (n "tip" C5 1)
    ];
    sail = line "sail" [
      (n "high" G5 3) (n "step" F5 1) (n "hold" E5 5) (n "turn" C5 3) (n "base" A4 4)
    ];
    open = line "open" [
      (gap 1) (n "lift" G4 2) (n "turn" D5 3) (n "rest" C5 6) (gap 4)
    ];
    climb = line "climb" [
      (n "call" F4 3) (n "rise" A4 2) (n "touch" D5 1) (n "air" F5 4)
      (n "answer" E5 3) (n "base" D5 3)
    ];
    wait = line "wait" [
      (n "pedal" E5 7) (n "upper" G5 1) (n "echo" D5 4) (n "pickup" A4 2) (gap 2)
    ];
    spray = line "spray" [
      (gap 2) (n "start" D5 2) (n "top" A5 3) (n "break" G5 1)
      (n "wave" F5 2) (n "back" D5 3) (n "up" F5 3)
    ];
    pull = line "pull" [
      (n "high" E5 4) (n "edge" Cs5 3) (n "low" A4 1) (n "curl" G4 3) (n "hang" E4 5)
    ];
    close = line "close" [
      (n "return" F4 2) (n "spark" B4 2) (n "rise" E5 2) (n "end" D5 10)
    ];
  };
  leadOrder = {
    inlet = [ "curve" "bend" "sail" "open" ];
    tide = [ "curve" "climb" "bend" "wait" ];
    crest = [ "spray" "sail" "bend" "pull" ];
    home = [ "curve" "bend" "open" "close" ];
  };
  at = builtins.elemAt;
  beat = name: key: text: rhythm name { inherit text; pitch = key; rule = "slot"; };
in {
  lead = { section, index, ... }:
    let motif = at leadOrder.${section} index;
    in lib.located (builtins.unsafeGetAttrPos motif calls)
      (level (if section == "home" then 0.89 else 1) calls.${motif});

  reply = { section, index, ... }:
    if section == "inlet" || section == "home" || index == 3 then silent
    else level 0.46 (if index == 0 then
      line "under" [ (rest quarter) (note "sigh" D4 half) (note "push" E4 quarter) ]
    else line "reply" [ (note "open" G4 (q 3 2)) (note "close" E4 eighth) (rest half) ]);

  pad = { tones, ... }@bar:
    let keys = { floor = at tones 1; third = at tones 2; air = at tones 3; top = at tones 4; };
    in line "pad-${bar.chord}" [ ((chord keys 4) // { gate = q 15 4; velocity = 0.155; }) ];

  glass = { section, tones, chord, last, ... }:
    let
      play = i:
        let tone = at [ 2 4 3 1 4 2 3 4 ] i;
        in if (section == "inlet" && i < 4) || (last && i > 3)
           then rest eighth
           else (note "step-${toString i}" (at tones tone + 12) eighth) // {
             gate = q 3 8; velocity = if i == 4 then 0.33 else 0.22;
           };
    in line "glass-${chord}-${if last then "stop" else if section == "inlet" then "sparse" else "full"}"
      (builtins.genList play 8);

  bass = { chord, tones, last, ... }:
    let root = at tones 0;
    in if last then line "resolve" [ (note "low" root 4) ]
       else level 0.86 (line "bass-${chord}" [
         (note "root" root (q 3 2)) (rest eighth) (note "echo" (root+12) eighth)
         (note "turn" (at tones 1 - 12) quarter) (rest eighth)
       ]);

  kick = { section, index, last, ... }:
    if last then beat "last" 34 "X..............."
    else if section == "inlet" then silent
    else if index == 3 then beat "fill" 34 "X.....x...x..o.."
    else beat "pulse" 34 "X......x..x.....";

  rim = { section, last, ... }:
    if section == "inlet" || last then silent
    else level 0.46 (beat "back" 55 "....x......oX...");

  hat = { section, last, ... }:
    if last then silent
    else level 0.23 (if section == "crest"
      then beat "shine" 106 "o.xo..x.o.xo..xo"
      else beat "sand" 106 "..x...o...x...o.");
}
