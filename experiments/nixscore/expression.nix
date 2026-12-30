# Optional study. Keep key length relative to the edited, stretched duration.
let
  time = import ./time.nix;
  inherit (builtins) elemAt foldl' isFloat isInt isList isString length;
  pair = p: isList p && length p == 2;
  unit = x: (isInt x || isFloat x) && x >= 0 && x <= 1;
  curve = points:
    let
      check = previous: p:
        let x = elemAt p 0; y = elemAt p 1;
        in assert pair p && unit x && unit y && x > previous; x;
    in isList points && length points >= 2 && length points <= 128
       && foldl' check (-1) points == 1 && elemAt (builtins.head points) 0 == 0;
in {
  validGain = points: points == null || (builtins.tryEval (curve points)).value;
  touch = { hold ? 1, legato ? null, gain ? null }:
    assert time.positive hold;
    assert legato == null || (isString legato && legato != "");
    assert gain == null || curve gain;
    { _type = "nixscore-touch-1"; hold = time.normalize hold; inherit legato gain; };

  # Absolute quarter-note positions in the arranged track.
  pedal = intervals:
    let
      check = previous: p:
        let down = elemAt p 0; up = elemAt p 1;
        in assert pair p && time.valid down && time.valid up;
           assert !(time.less down 0) && time.less previous down && time.less down up; up;
    in assert isList intervals && length intervals > 0;
       builtins.deepSeq (foldl' check (-1) intervals) {
         _type = "nixscore-pedal-1";
         spans = map (map time.normalize) intervals;
       };
}
