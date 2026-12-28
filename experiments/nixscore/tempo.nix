# A small PPQ clock experiment. Input tempo changes are in chronological
# order, in integer microseconds per quarter note.
let
  t = import ./time.nix;
  inherit (builtins) div foldl' isInt;
  start = { at = t.zero; micros = t.zero; tempo = 500000; };
  microsAt = anchor: at:
    t.add anchor.micros (t.multiply (t.subtract at anchor.at) anchor.tempo);
  append = previous: change:
    assert isInt change.tempo && change.tempo > 0;
    assert !(t.less change.at previous.at);
    let
      micros = microsAt previous change.at;
    in builtins.deepSeq micros {
      inherit (change) at tempo;
      inherit micros;
      # Keep previous anchors linked so queries can walk back from the end.
      inherit previous;
    };
  locate = anchor: at:
    if t.less at anchor.at then locate anchor.previous at else anchor;
  nearest = q:
    let
      whole = div q.num q.den;
      rest = q.num - whole * q.den;
      other = q.den - rest;
      even = (div whole 2) * 2 == whole;
    in if rest < other || (rest == other && even) then whole else whole + 1;
in changes:
let
  last = foldl' append start changes;
  micros = at:
    assert !(t.less at 0);
    microsAt (locate last at) at;
  frame = rate: at:
    assert isInt rate && rate > 0;
    nearest (t.multiply (micros at) (t.fraction rate 1000000));
in {
  inherit micros frame;
  bounds = rate: note: {
    on = frame rate note.at;
    off = frame rate (t.add note.at note.duration);
  };
}
