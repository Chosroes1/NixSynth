# A linear BPM segment between two resolved marker positions. The clock
# still accumulates rational microseconds; only nonlinear queries are rounded.
left: right:
let
  t = import ./time.nix;
  number = x: let v = t.normalize x; in 1.0 * v.num / v.den;
  approximate = scale: x: t.fraction (builtins.floor (x * scale + 0.5)) scale;

  # Nix has no log1p/expm1. Reduce the argument before summing a short
  # series, retaining the small increment for almost constant tempos.
  ln2 = 0.6931471805599453;
  log1p = x:
    if x > 1 then ln2 + log1p ((x - 1) / 2)
    else if x < -0.5 then log1p (2 * x + 1) - ln2
    else let
      z = x / (2 + x);
      odd = n: if n > 35 then 0.0 else 1.0 / n + z * z * odd (n + 2);
    in 2 * z * odd 1;
  logRatio = r: if r < 0.5 then logRatio (2 * r) - ln2 else log1p (r - 1);
  expm1 = x:
    if x > 0.5 || x < -0.5 then
      let half = expm1 (x / 2); in half * (2 + half)
    else let series = n: if n > 16 then 0.0 else x / n * (1 + series (n + 1));
         in series 1;
  sqrt = x:
    let improve = v: n:
          let next = 0.5 * (v + x / v);
          in if n == 0 || next == v then next else improve next (n - 1);
    in improve (if x > 1 then x else 1.0) 128;

  span = t.subtract right.at left.at;
  length = number span;
  a = number left.bpm;
  b = number right.bpm;
  byQ = left.ramp == "q";
  sum = t.add left.bpm right.bpm;
  duration = t.multiply (t.multiply 120000000 span) (t.fraction sum.den sum.num);
  k = (b - a) / (if byQ then length else number duration / 1000000);
  elapsed = x:
    let
      u = x / length;
      r = k * x / a;
      log = if r > -0.5 then log1p r else logRatio ((1 - u) + u * b / a);
    in if k == 0 then 60 * x / a
       else if byQ then 60 * log / k
       else 120 * x / (a + sqrt ((1 - u) * a * a + u * b * b));
  distance = dt:
    if !byQ || k == 0 then dt * (a + 0.5 * k * dt) / 60
    else a * expm1 (k * dt / 60) / k;
in assert builtins.elem left.ramp [ "q" "seconds" ] && t.positive span;
{
  micros = x: if !byQ && x == span then duration
              else approximate 1000000 (1000000 * elapsed (number x));
  position = us: approximate 1000000000000 (distance (number us / 1000000));
}
