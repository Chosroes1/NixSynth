let
  inherit (import ./sketch.nix) base sessions;
  inherit (import ../../timeline-session.nix) edit preview;
  inherit (sessions) original follow;
  slow = after: edit base follow "tempos" "slow" after;
  missing = slow { position = { bar = 2; beat = 4; }; bpm = 60; };
  faster = slow { position.bar = 3; bpm = 90; };
  remove = slow null;
  show = a: b: preview base a b 8;
in {
  changeMeter = show original follow;
  changeBpm = show follow faster;
  deleteTempo = show faster remove;
  undo = show faster follow;
  cancel = show follow follow;
  conflict = show follow missing;
}
