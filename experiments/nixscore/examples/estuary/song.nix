# Estuary · sixteen bars in four panels. Track and occurrence names survive
# reordering; use fresh bar names when copying a passage.
{ lib }:
let
  inherit (lib) project place sequence occurrence instrument;
  inherit (lib.pitches) D2 G2 A2 C3 D4 E4 F3 G3 A3 C4 F4 A4;
  Bb2 = lib.pitches.As2;
  Bb3 = lib.pitches.As3;
  # The bass can take an inversion independently of the four upper voices.
  harmony = {
    dm = [ D2 F3 A3 C4 E4 ];
    bb = [ Bb2 F3 A3 D4 F4 ];
    f  = [ A2 F3 C4 E4 A4 ];
    c  = [ C3 G3 C4 D4 E4 ];
    gm = [ G2 F3 Bb3 D4 A4 ];
    am = [ A2 G3 C4 E4 A4 ];
    sus = [ A2 G3 A3 D4 E4 ];
    a7 = [ A2 G3 A3 lib.pitches.Cs4 E4 ];
    d6 = [ D2 F3 A3 lib.pitches.B3 E4 ];
  };
  sections = {
    inlet = [ "dm" "bb" "f"  "c" ];
    tide  = [ "dm" "gm" "bb" "sus" ];
    crest = [ "gm" "am" "bb" "a7" ];
    home  = [ "dm" "bb" "c"  "d6" ];
  };
  order = [ "inlet" "tide" "crest" "home" ];
  voices = import ./voices.nix { inherit lib; };
  track = name: instrument: makeBar:
    let
      part = section:
        let
          bar = index:
            let
              chord = builtins.elemAt sections.${section} index;
              id = "${section}-${toString (index+1)}";
              pos = if builtins.elem name [ "glass" "bass" "pad" ]
                    then builtins.unsafeGetAttrPos chord harmony
                    else builtins.unsafeGetAttrPos name voices;
              phrase = lib.located pos (makeBar {
                inherit section index chord;
                tones = harmony.${chord};
                last = section == "home" && index == 3;
              });
            in place (toString (index+1)) (occurrence "${name}/${id}" phrase);
        in place section (sequence (builtins.genList bar 4));
    in { inherit instrument; score = sequence (map part order); };
in project {
  id = "estuary";
  title = "Estuary";
  bpm = 104;
  tracks = {
    lead = track "lead" (instrument "pluck" {
      pick = 0.19; decay = 0.62; attack = 0.002; release = 0.48; harmonics = 18; pan = -0.09;
    }) voices.lead;
    reply = track "reply" (instrument "reed" {
      pick = 0.38; decay = 1.3; attack = 0.046; release = 0.55; harmonics = 7; pan = 0.32;
    }) voices.reply;
    glass = track "glass" (instrument "pluck" {
      pick = 0.13; decay = 0.35; harmonics = 12; pan = -0.46;
    }) voices.glass;
    pad = track "pad" (instrument "reed" {
      pick = 0.43; decay = 5; attack = 0.22; release = 0.84; harmonics = 4; pan = 0.1;
    }) voices.pad;
    bass = track "bass" (instrument "pluck" {
      pick = 0.35; decay = 1.2; harmonics = 6; attack = 0.004;
    }) voices.bass;
    kick = track "kick" (instrument "kick" { pick = 0.17; decay = 0.087; release = 0.11; }) voices.kick;
    rim = track "rim" (instrument "snare" { pick = 0.33; decay = 0.058; pan = 0.13; }) voices.rim;
    hat = track "hat" (instrument "hat" { pick = 0.12; decay = 0.028; pan = 0.5; }) voices.hat;
  };
}
