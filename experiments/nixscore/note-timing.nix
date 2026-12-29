# Shared by single-note drafts and the versioned onset study.
let
  inherit (import ./time.nix) valid positive add subtract;
  move = keepOff: {
    version = 1;
    valid = p: builtins.attrNames p == [ "by" ] && valid p.by;
    apply = p: n: { at = add n.at p.by; }
      // (if keepOff then { duration = subtract n.duration p.by; } else {});
  };
in {
  shift = move false;
  shiftKeepOff = move true;
  setGate = {
    version = 1;
    valid = p: builtins.attrNames p == [ "value" ] && positive p.value;
    apply = p: _: { duration = p.value; };
  };
}
