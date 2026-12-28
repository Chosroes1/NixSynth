# A project-defined oscillator. Evaluate a Nix function at 64 phases once.
{ lib }:
let
  abs = x: if x < 0 then -x else x;
  triangle = phase: 1.0 - 4.0 * abs (phase - 0.5);
  # Bend the first half-cycle to break odd-harmonic symmetry.
  shape = phase: triangle (if phase < 0.25 then phase * 2.0 else (phase + 0.5) / 1.5);
  cycle = builtins.genList (i: shape (i / 64.0)) 64;
  inherit (lib) project occurrence instrument line note rest;
  inherit (lib.pitches) A3 E4 B4 D5 Cs5;
in project {
  id = "bent-triangle";
  title = "Bent Triangle";
  bpm = 96;
  tracks.wave = {
    instrument = instrument "table" {
      inherit cycle;
      pick = 0.1;
      attack = 0.012;
      release = 0.55;
      decay = 0.68;
    };
    score = occurrence "single" (line "arch" [
      (note "foot" A3 1) (note "rise" E4 lib.third) (note "crest" B4 lib.third)
      (note "skip" D5 lib.third) (note "return" Cs5 1) (rest 1)
    ]);
  };
}
