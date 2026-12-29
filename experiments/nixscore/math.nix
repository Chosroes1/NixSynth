let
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
in { inherit ln2 log1p logRatio expm1; }
