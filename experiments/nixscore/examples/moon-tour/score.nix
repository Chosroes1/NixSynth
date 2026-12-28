# Moon Tour, bars 29–36 (zero-based). Music by ZUN, MIDI by KR. Palto47.
# Unofficial Touhou Project fan work. See README.md for terms.
{ lib }:
let
  inherit (lib.pitches) D1 E1 Fs1 E3 Fs3 Gs3 A3 B3 Cs4 D4 E4 Fs4 Gs4 A4 As4 B4 Cs5;
  inherit (builtins) elemAt genList;
  # Each bar has 16 steps. A hit has a start step, a gate in steps and a chord.
  hit = step: gate: keys: { inherit step gate keys; };
  short = lib.time.fraction 1 2;
  accent = pitch: velocity: { inherit pitch velocity; };
  twice = phrase: phrase ++ phrase;
  endings = phrase: turn: finish: phrase ++ [ turn ] ++ phrase ++ [ finish ];

  # Piano dyads doubled an octave above. The last chord of bar 29 crosses the barline.
  pianoHit = step: gate: low: high: hit step gate [
    low (accent high 125) (low + 12) (accent (high + 12) 125)
  ];
  opening = [
    (pianoHit 0 2 A3 Cs4) (pianoHit 2 2 Cs4 Fs4) (pianoHit 4 2 Fs4 A4)
    (pianoHit 6 2 E4 Gs4) (pianoHit 8 2 B3 E4) (pianoHit 10 3 Fs3 B3)
    (pianoHit 14 4 A3 Cs4)
  ];
  answer = low: [
    (pianoHit 2 2 Cs4 Fs4) (pianoHit 4 2 Gs4 B4) (pianoHit 6 2 Fs4 A4)
    (pianoHit 8 2 E4 Gs4) (pianoHit 10 2 Cs4 E4)
    (pianoHit 12 2 low B3) (pianoHit 14 2 E3 Gs3)
  ];
  run = [
    (pianoHit 0 2 Fs3 A3) (pianoHit 3 2 A3 Cs4) (pianoHit 6 1 E4 Gs4)
    (pianoHit 7 1 Fs4 A4) (pianoHit 8 2 E4 Gs4) (pianoHit 10 2 B3 E4)
    (pianoHit 12 2 Gs3 B3) (pianoHit 14 2 B3 E4)
  ];
  piano = [
    opening (answer Gs3) run [ (pianoHit 0 14 A3 Cs4) ]
    opening (answer Fs3) run [ (pianoHit 0 14 Cs4 Fs4) ]
  ];

  # One progression, played as held strings and staccato octave arpeggios.
  minor = [ Cs4 Fs4 A4 ];
  major = [ Fs4 As4 Cs5 ];
  harmony = endings [
    [ [ A3 D4 Fs4 ] [ B3 E4 Gs4 ] ]
    [ minor [ E4 Gs4 B4 ] ]
    [ [ D4 Fs4 A4 ] [ E4 Gs4 B4 ] ]
  ] [ minor ] [ major ];
  strings = map (chords:
    if builtins.length chords == 1 then [ (hit 0 16 (elemAt chords 0)) ]
    else [ (hit 0 8 (elemAt chords 0)) (hit 8 8 (elemAt chords 1)) ]
  ) harmony;
  arpeggio = bar: chords: genList (step:
    let
      chord = elemAt chords (if step < 8 then 0 else builtins.length chords - 1);
      slot = if step < 8 then step else step - 8;
      root = elemAt chord 0;
      pitch = elemAt [ root (elemAt chord 1) root (elemAt chord 2)
        (root + 12) root (elemAt chord 1) (elemAt chord 2) ] slot;
      low = if bar == 4 && builtins.elem slot [ 0 2 5 ] then accent pitch 69 else pitch;
    in hit step short [ low (pitch + 12) ]
  ) 16;
  clav = genList (bar: arpeggio bar (elemAt harmony bar)) 8;

  # Rock and jazz bass share a root/fifth figure.
  bassBar = left: right: builtins.concatLists (genList (beat:
    let root = if beat < 2 then left else right;
    in [ (hit (4 * beat) 2 [ root ]) (hit (4 * beat + 2) 1 [ (root + 7) ]) ]
  ) 4);
  bass = twice [ (bassBar D1 E1) (bassBar Fs1 E1) (bassBar D1 E1) (bassBar Fs1 Fs1) ];

  # Brass calls. The synth doubles only the upper line. The reply skips one pickup.
  calls = pitch:
    let pair = gate: [ (hit 0 gate [ pitch ]) (hit 8 1 [ pitch ]) ];
    in [ (pair 2) (pair 1) (pair 1) ];
  melody = endings (calls Fs4) [
    (hit 0 4 [ Fs4 ]) (hit 4 1 [ Cs4 ]) (hit 6 4 [ A4 ])
    (hit 10 4 [ Gs4 ]) (hit 14 1 [ Fs4 ])
  ] [ (hit 0 14 [ Fs4 ]) ];
  double = voices: map (map (n:
    let pitch = builtins.head n.keys; in n // { keys = voices pitch; }
  )) melody;
  lead = double (p: [ p (accent (p + 12) 115) ]);
  synth = double (p: [ (p + 12) ]);
  reply = endings (calls Cs5) [
    (hit 0 4 [ Cs5 ]) (hit 6 4 [ Cs5 ]) (hit 10 4 [ B4 ]) (hit 14 1 [ A4 ])
  ] [ (hit 0 14 [ Cs5 ]) ];

  # Drum numbers are the original kit keys. Only the final bar uses the fill.
  drum = step: hit step short;
  groove = [
    (drum 0 [ 36 42 ]) (drum 2 [ 36 46 ]) (drum 4 [ 38 42 ]) (drum 6 [ 34 36 46 ])
  ];
  backbeat = [ (drum 12 [ 34 38 42 ]) (drum 14 [ 36 46 ]) ];
  odd = groove ++ [ (drum 8 [ 36 42 ]) (drum 10 [ 36 46 ]) ] ++ backbeat ++ [ (drum 15 [ 36 ]) ];
  even = groove ++ [ (drum 8 [ 34 36 42 ]) (drum 10 [ 46 ]) ] ++ backbeat;
  fill = groove ++ [
    (drum 8 [ 34 36 40 42 ]) (drum 9 [ 34 40 ]) (drum 10 [ 34 40 46 ])
    (drum 11 [ 34 40 ]) (drum 12 [ 34 38 40 42 ]) (drum 14 [ 34 36 40 46 ])
  ];
  drums = endings [ odd even odd ] even fill;

  # Preserve the event addresses used by existing sessions and the noise generator.
  part = import ./events.nix { inherit lib; };
in {
  id = "moon-tour-116-32-61732a8c8e32770f";
  bpm = 158;
  length = 32;
  parts = {
    track-1 = part 0 105 [ 469 525 581 645 653 709 765 829 ] piano;
    track-2 = part 1 104 [ 218 230 242 254 260 272 284 296 ] strings;
    track-3 = part 2 127 [ 809 875 939 1003 1067 1131 1195 1259 ] clav;
    track-4 = part 3 127 [ 214 230 246 262 278 294 310 326 ] bass;
    track-5 = part 4 127 [ 214 230 246 262 278 294 310 326 ] bass;
    track-6 = part 5 100 [ 50 58 66 74 94 102 110 118 ] lead;
    track-7 = part 6 115 [ 44 48 52 56 64 68 72 76 ] reply;
    track-8 = part 7 115 [ 44 48 52 56 66 70 74 78 ] synth;
    track-9 = part 9 100 [ 468 506 542 580 616 654 690 728 ] drums;
  };
}
