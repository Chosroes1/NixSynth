# One beat = one quarter note in this experiment. Never round musical time.
let
  inherit (builtins) div isInt;
  gcd = a: b: if b == 0 then a else gcd b (a - (div a b) * b);
  abs = n: if n < 0 then -n else n;
  fraction = num: den:
    if !(isInt num && isInt den && den > 0) then
      throw "Expected integer numerator and positive integer denominator"
    else
      let g = gcd (abs num) den;
      in { num = div num g; den = div den g; };
  normalize = x:
    if isInt x then fraction x 1
    else if builtins.isAttrs x && x ? num && x ? den then fraction x.num x.den
    else throw "Beat must be an integer or { num, den }";
  common = f: a: b:
    let
      x = normalize a;
      y = normalize b;
      g = gcd x.den y.den;
      left = div y.den g;
      right = div x.den g;
    in f (x.num * left) (y.num * right) (x.den * left);
  # Signed beat offsets may be zero. Reject extra fields in rule data.
  valid = x: isInt x || builtins.isAttrs x
    && builtins.attrNames x == [ "den" "num" ]
    && isInt x.num && isInt x.den && x.den > 0;
in {
  inherit fraction normalize valid;
  positive = x: valid x && (if isInt x then x else x.num) > 0;
  zero = fraction 0 1;
  add = common (a: b: den: fraction (a + b) den);
  subtract = common (a: b: den: fraction (a - b) den);
  less = common (a: b: _: a < b);
  multiply = a: b:
    let
      x = normalize a;
      y = normalize b;
      # Cancel before multiplying to limit intermediate integer growth.
      g = gcd (abs x.num) y.den;
      h = gcd (abs y.num) x.den;
    in fraction ((div x.num g) * (div y.num h)) ((div x.den h) * (div y.den g));
}
