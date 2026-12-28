let
  inherit (import ../../time.nix) positive multiply less;
  durationRule = key: transform: {
    version = 1;
    valid = p: builtins.attrNames p == [ key ] && positive p.${key};
    apply = p: n: { duration = transform p.${key} n.duration; };
  };
in (import ../performance/functions.nix) // {
  scaleGate = durationRule "factor" multiply;
  limitGate = durationRule "limit" (limit: d: if less limit d then limit else d);
  minimumGate = durationRule "minimum" (minimum: d: if less d minimum then minimum else d);
  setGate = durationRule "value" (value: _: value);
}
