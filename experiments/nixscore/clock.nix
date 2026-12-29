# Rational step clock with optional linear BPM segments. At a boundary the
# last change wins, including when several MIDI messages share a tick.
let
  t = import ./time.nix;
  inherit (builtins) div foldl' isInt;
  start = { at = t.zero; micros = t.zero; tempo = 500000; };
  number = x: let v = t.normalize x; in 1.0 * v.num / v.den;
  bounded = scale: x: t.fraction (builtins.floor (x * scale + 0.5)) scale;
  # Bound products of unrelated denominators after a ramp. At the
  # project's 60 s horizon 60e6 microseconds * 1e9 fits in signed int64.
  fits = a: b: (t.normalize a).den <= div 1000000000 (t.normalize b).den;
  microsAt = anchor: at:
    let
      x = t.subtract at anchor.at;
      elapsed = if anchor ? curve then anchor.curve.micros x else t.multiply x anchor.tempo;
      exact = !(anchor.curved or false) && !(anchor ? curve)
        || (anchor ? curve || fits x anchor.tempo) && fits anchor.micros elapsed;
    in if x == t.zero then anchor.micros
       else if exact then t.add anchor.micros elapsed
       else bounded 1000000 (number anchor.micros + (if anchor ? curve then number elapsed
                              else number x * number anchor.tempo));
  append = previous: change:
    assert t.positive change.tempo && t.valid change.at;
    assert !(t.less change.at previous.at);
    let
      micros = microsAt previous change.at;
    in builtins.deepSeq micros (builtins.intersectAttrs { curve = null; } change // {
      inherit (change) at tempo;
      inherit micros;
      curved = previous ? curve || previous.curved or false;
      # Keep previous anchors linked so queries can walk back from the end.
      inherit previous;
    });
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
  count = builtins.length changes;
  segment = i:
    let
      change = builtins.elemAt changes i;
      next = builtins.elemAt changes (i + 1);
    in if !(change ? ramp) then change
       else if i + 1 >= count then throw "Missing tempo ramp endpoint"
       else if t.normalize change.tempo == t.normalize next.tempo then change
       else change // { curve = import ./ramp.nix change next; };
  resolved = if builtins.any (c: c ? ramp) changes then builtins.genList segment count else changes;
  last = foldl' append start resolved;
  micros = at:
    assert !(t.less at 0);
    microsAt (locate "at" last at) at;
  position = us:
    assert t.valid us && !(t.less us 0);
    let
      anchor = locate "micros" last us;
      period = t.normalize anchor.tempo;
      dt = t.subtract us anchor.micros;
    in if dt == t.zero then t.normalize anchor.at
       else if anchor ? curve then t.add anchor.at (anchor.curve.position dt)
       else if anchor.curved or false then bounded 1000000000000 (number anchor.at + number dt / number period)
       else t.add anchor.at (t.multiply dt (t.fraction period.den period.num));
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
