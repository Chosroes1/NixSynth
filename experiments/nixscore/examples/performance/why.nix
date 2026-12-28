let
  inherit (import ../../performance-score.nix) explain;
  inherit (import ./ensemble.nix) takes target play new lift song;
  session = import ./reopen.nix;
  focus = take: explain take target;
  pre = target // { path = [ "keys" "pre" "c" ]; };
in {
  changed = focus takes.liftFirst;
  skipped = focus takes.originalPitch;
  unchanged = focus takes.liftLast;
  bypassed = focus takes.bypass;
  same = focus (play new [ (lift // { params.semitones = 0; }) ]);
  pending = explain session.takes.pending pre;
  accepted = explain session.takes.accepted pre;
  blocked = focus session.takes.downstream;
  reused = explain session.takes.downstream session.intro;
  missing = explain (session.load (song "gone" 0.9) session.saved) session.intro;
  repaired = explain session.takes.recovered session.bridge;
}
