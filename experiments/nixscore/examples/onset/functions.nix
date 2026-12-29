let
  inherit (import ../../time.nix) valid add subtract;
  move = keepOff: {
    version = 1;
    valid = p: builtins.attrNames p == [ "by" ] && valid p.by;
    apply = p: n: { at = add n.at p.by; }
      // (if keepOff then { duration = subtract n.duration p.by; } else {});
  };
in (import ../articulation/functions.nix) // {
  shift = move false;
  shiftKeepOff = move true;
}
