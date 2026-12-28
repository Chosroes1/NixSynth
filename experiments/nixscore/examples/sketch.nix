# Open with studio.py --project or use workbench.py inspect.
{ lib }:
let
  inherit (lib) located note chord line rest eighth quarter half occurrence place;
  inherit (lib.pitches) D4 F4 A4 E5;
  bar = line "water" [
    (located __curPos (note "rise" D4 eighth))
    (rest eighth)
    (located __curPos (chord { left = F4; right = A4; } quarter))
    (located __curPos ((note "glint" E5 half) // { gate = eighth; velocity = 0.52; }))
  ];
  play = name: phrase: place name (occurrence name phrase);
  soften = n: n.velocity * 0.8;
in (lib.project {
  id = "sketch";
  title = "Sketch";
  bpm = 96;
  tracks.bells.score = lib.sequence [
    (play "a" bar)
    (play "b" (lib.transpose 5 bar))
    (play "c" bar)
  ];
}) // {
  tools.soften = n: { velocity = soften n; };
  velocityRules.soften = { version = 1; apply = soften; };
  tools.late = n: { at = lib.time.add n.at lib.sixteenth; };
}
