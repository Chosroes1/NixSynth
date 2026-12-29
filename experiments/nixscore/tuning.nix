# Optional static pitch expressions. Store data, never the scale function,
# on a note. A numeric base has the same meaning as a legacy numeric pitch.
let
  inherit (builtins) all div elemAt foldl' head isAttrs isFloat isInt isList length;
  inherit (import ./math.nix) ln2 logRatio expm1;
  number = x: isInt x || isFloat x;
  check = ok: msg: if ok then true else throw "Tuning: ${msg}";
  tag = "nixscore-pitch-1";
  tagged = x: isAttrs x && (x._type or null) == tag;
  source = kind: args: args // { _type = tag; inherit kind; };
  motion = { points ? [ [ 0 0 ] [ 1 0 ] ], vibrato ? [ 0 0 ] }: {
    _type = "nixscore-motion-1";
    inherit points vibrato;
  };
  hz = value: source "hz" { inherit value; };
  cents = base: value: source "cents" { inherit base value; };
  ratio = base: num: den: source "ratio" { inherit base num den; };
  equal = { base, divisions, period ? [ 2 1 ] }: degree:
    source "equal" { inherit base divisions period degree; };
  just = { base, ratios, period ? [ 2 1 ] }: degree:
    source "just" { inherit base ratios period degree; };
  scale = { base, steps, period ? [ 2 1 ] }: degree:
    source "scale" { inherit base steps period degree; };

  # Keep integer octaves exact. Limit the exponent before range reduction.
  power = x:
    assert check (x >= -64 && x <= 64) "interval exceeds 64 octaves";
    if x < 0 then 1.0 / power (-x)
    else if x >= 1 then 2.0 * power (x - 1)
    else 1.0 + expm1 (ln2 * x);
  quotient = pair:
    assert check (isList pair && length pair == 2 && all (x: isInt x && x > 0) pair)
      "expected [ positiveNumerator positiveDenominator ]";
    1.0 * head pair / elemAt pair 1;
  interval = x:
    if number x then power (x / 1200.0) else quotient x;
  degreeRatio = p:
    let
      period = quotient p.period;
      steps = if p.kind == "just" then map quotient p.ratios else map interval p.steps;
      size = length steps;
      valid = foldl' (prev: x:
        assert check (x > prev && x < period) "steps must increase strictly within the period";
        x) 0 steps;
      # div truncates towards zero. Degree -1 is the final step one period down.
      q = div p.degree size;
      cycle = if q * size > p.degree then q - 1 else q;
      repeat = n: if period == 2 then power n else power (n * (logRatio period / ln2));
    in
    assert check (isInt p.degree && p.degree >= -1000000000 && p.degree <= 1000000000)
      "expected an integer degree within ±10^9";
    assert check (period > 1) "period must exceed unison";
    if p.kind == "equal" then
      assert check (isInt p.divisions && p.divisions > 0) "expected positive integer divisions";
      repeat (1.0 * p.degree / p.divisions)
    else
      assert check (size > 0 && head steps == 1 && valid > 0) "scale must start at unison";
      repeat cycle * elemAt steps (p.degree - cycle * size);

  frequency = p:
    let f =
      if number p then 440.0 * power ((p - 69.0) / 12)
      else if !tagged p then throw "Tuning: invalid pitch source"
      else if p.kind == "hz" then p.value
      else if p.kind == "cents" then
        assert check (number p.value) "expected numeric cents";
        frequency p.base * power (p.value / 1200.0)
      else if p.kind == "ratio" then frequency p.base * quotient [ p.num p.den ]
      else if builtins.elem p.kind [ "equal" "just" "scale" ] then frequency p.base * degreeRatio p
      else throw "Tuning: unknown pitch kind";
    in assert check (number f && f > 0 && f < 1.0e100) "expected a positive finite frequency";
       f;

  resolve = pitchSource:
    let
      frequencyHz = frequency pitchSource;
      key = 69.0 + 12.0 * (logRatio (frequencyHz / 440.0) / ln2);
      # A few ulps at either endpoint must not exclude keys 0 and 127.
      pitch = if key < 0 then 0.0 else if key > 127 then 127.0 else key;
    in assert check (frequencyHz > 8 && frequencyHz < 13000
         && key >= -1.0e-12 && key <= 127.000000000001) "outside playable range (MIDI 0..127)";
       { inherit pitchSource frequencyHz pitch; };
in {
  inherit motion hz cents ratio equal just scale tagged frequency resolve;
}
