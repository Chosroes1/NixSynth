# A shared eighth-note return. Changing the effect leaves the score untouched.
{ tracks, bpm, rate, sum, delay, gain, drive }:
let
  inherit (tracks) lead reply bass pad glass kick rim hat;
  eighth = builtins.floor (rate * 30.0 / bpm + 0.5);
in {
  nodes = {
    drums = sum [ kick rim hat ];
    melody = sum [ lead reply ];
    dry = sum [ bass "drums" glass "melody" pad ];
    send = delay eighth "melody";
    colour = drive 1.5 "send";
    return = gain 0.25 "colour";
    master = sum [ "dry" "return" ];
  };
  output = "master";
}
