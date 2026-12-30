# Night Crossing · original score by ChatGPT (Codex).
{ lib }:
let
  inherit (lib) instrument line note rest place occurrence sequence;
  inherit (lib.pitches) A2 B2 C3 D3 E3 G2 A4 B4 C5 D5 E5 G5;
  inherit (import ../dsp/bus.nix) feedback linear point;
  half = lib.time.fraction 1 2;

  # Four-bar cells rotate under a changing upper line.
  cycle = xs: i: builtins.elemAt xs (i - 4 * builtins.div i 4);
  bars = make: sequence (builtins.genList (i:
    let id = "bar-${toString (i + 1)}";
    in place id (occurrence id (make i))
  ) 36);
  hit = id: pitch: span: (note id pitch span) // { gate = half; velocity = 0.39; };
  lantern = i:
    let
      turn = cycle [ C5 E5 D5 B4 ] i;
      crest = cycle [ G5 D5 E5 C5 ] i;
      answer = if i < 12 then A4 else if i < 24 then B4 else E5;
    in line "lights" (
      if i == 30 then [ (rest 2) (hit "wake" D5 1) (hit "wake-high" G5 1) ]
      else if i == 35 then [ (hit "land" C5 1) (rest 2) (note "home" A4 1) ]
      else [
        (hit "rise" turn 1)
        (rest half)
        (hit "top" crest half)
        (if i < 8 || i == 29 then rest 1 else hit "turn" turn 1)
        (hit "answer" answer 1)
      ]);
  keel = i: line "current" (
    if i == 30 then [ (rest 2) (note "return" D3 2) ]
    else if i == 35 then [ (note "home" A2 4) ]
    else [
      (note "low" (cycle [ A2 C3 G2 D3 ] i) 2)
      (note "high" (cycle [ E3 G2 B2 A2 ] i) 1)
      (rest 1)
    ]);
in lib.project {
  id = "night-crossing";
  title = "Night Crossing";
  timeline = {
    meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
    tempos = {
      start = { position = 0; bpm = 120; };
      turn = { position = 120; bpm = 80; ramp = "seconds"; };
      land = { position = 136; bpm = 120; };
    };
  };
  tracks = {
    keys = {
      score = bars lantern;
      instrument = instrument "pluck" { decay = 2.4; pan = 0.22; harmonics = 6; release = 0.4; };
      sustainPedal = [ [ 119 121 ] [ 143 145 ] ];
    };
    bass = {
      score = lib.mapNotes "soft" (n: n // { velocity = 0.32; }) (bars keel);
      instrument = instrument "reed" { attack = 0.045; decay = 3; pan = -0.18; harmonics = 4; release = 0.2; };
    };
  };
  mix = { tracks, sum, gain, ... }: {
    output = "master";
    nodes = {
      tap = feedback { frames = 13230; amount = 0.54; tail = 66150; } tracks.keys;
      wake = gain ((linear [ (point 0 0.28) (point 120 0.6) (point 136 0.3) ]) // {
        interpolate = "q";
      }) "tap";
      master = sum [ tracks.keys tracks.bass "wake" ];
    };
  };
}
