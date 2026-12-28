# Stress fixture: four cycles of Lanterns and a quieter octave double per voice.
{ input }:
let
  s = import ../nixscore/score.nix;
  inherit (import ../nixscore/examples/piece.nix) bpm score;
  inherit (import ../nixscore/edits.nix) resolve;
  double = name: interval:
    s.transpose interval (s.mapNotes "softer" (v: v // { velocity = v.velocity * 0.5; })
      (score // { events = builtins.filter (e: builtins.elemAt e.ref.path 1 == name) score.events; }));
  extra = s.par [
    (s.place "air" (double "high" 12))
    (s.place "sub" (double "low" (-12)))
  ];
  pair = s.par [ (s.place "main" score) (s.place "dbl" extra) ];
  song = s.repeatNamed [ "I" "II" "III" "IV" ] pair;
in {
  title = "Lanterns XL";
  inherit bpm;
  after = resolve song (builtins.fromJSON (builtins.readFile input));
}
