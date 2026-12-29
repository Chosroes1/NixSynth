# A step clock in rational microseconds per quarter. At a boundary the
# last change wins, including when several MIDI messages share a tick.
let
  t = import ./time.nix;
  inherit (builtins) div foldl' isInt;
  start = { at = t.zero; micros = t.zero; tempo = 500000; };
  microsAt = anchor: at:
    t.add anchor.micros (t.multiply (t.subtract at anchor.at) anchor.tempo);
  append = previous: change:
    assert t.positive change.tempo && t.valid change.at;
    assert !(t.less change.at previous.at);
    let
      micros = microsAt previous change.at;
    in builtins.deepSeq micros {
      inherit (change) at tempo;
      inherit micros;
      # Keep previous anchors linked so queries can walk back from the end.
      inherit previous;
    };
  locate = field: anchor: x:
    if t.less x anchor.${field} then locate field anchor.previous x else anchor;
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
    microsAt (locate "at" last at) at;
  position = us:
    assert t.valid us && !(t.less us 0);
    let
      anchor = locate "micros" last us;
      period = t.normalize anchor.tempo;
    in t.add anchor.at (t.multiply (t.subtract us anchor.micros) (t.fraction period.den period.num));
  fromFrame = rate: index:
    assert isInt rate && rate > 0 && isInt index && index >= 0;
    position (t.multiply index (t.fraction 1000000 rate));
  frame = rate: at:
    assert isInt rate && rate > 0;
    nearest (t.multiply (micros at) (t.fraction rate 1000000));
in builtins.seq last {
  inherit micros frame position fromFrame;
  seconds = at: t.multiply (micros at) (t.fraction 1 1000000);
  fromSeconds = sec: position (t.multiply sec 1000000);
  bounds = rate: note: {
    on = frame rate note.at;
    off = frame rate (t.add note.at note.duration);
  };
}
