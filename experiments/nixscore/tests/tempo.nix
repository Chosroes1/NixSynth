let
  t = import ../time.nix;
  clock = import ../tempo.nix;
  song = clock [
    { at = 1; tempo = 1000000; }
    { at = 2; tempo = 750000; }
    { at = 2; tempo = 250000; }
  ];
  fails = expr: !(builtins.tryEval (builtins.deepSeq expr true)).success;
in {
  tempoDefault = song.micros 1 == t.normalize 500000;
  tempoBoundary = song.micros 2 == t.normalize 1500000;
  simultaneousTempo = song.micros 3 == t.normalize 1750000;
  tempoStart = (clock [ { at = 0; tempo = 600000; } ]).frame 48000 1 == 28800;
  crossing = song.bounds 44100 { at = t.fraction 1 2; duration = 2; }
    == { on = 11025; off = 71662; };
  halves = map ((clock []).frame 1) [ 1 3 5 7 ] == [ 0 2 2 4 ];
  badTempo = fails ((clock [ { at = 1; tempo = 0; } ]).micros 1);
  badOrder = fails ((clock [ { at = 1; tempo = 1; } { at = 0; tempo = 2; } ]).micros 2);
  negativePosition = fails (song.frame 44100 (-1));
}
