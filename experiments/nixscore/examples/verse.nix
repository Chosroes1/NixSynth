let
  s = import ../score.nix;
  inherit (import ../edits.nix) resolve playable trace;
  third = s.time.fraction 1 3;
  hit = {
    at = 0;
    duration = third;
    pitch = 69;
    velocity = 0.8;
    params = { pick = 0.215; damping = 0.6; };
  };
  verse = events: s.pattern "verse" { length = 4; inherit events; };
  target = { path = [ "3" ]; pattern = "verse"; event = "hit"; };
  edit = { ref = target; set.params.pick = 0.4; };
  run = events: edits: resolve (s.repeat 3 (verse events)) edits;
  before = run { inherit hit; } [];
  after = run { inherit hit; } [ edit ];
  changed = run { hit = hit // { pitch = 72; }; } [ edit ];
  summarize = result: map (e: {
    inherit (e.value) at pitch;
    inherit (e.value.params) pick;
  }) (playable result).events;
in {
  inherit (after) length;
  original = summarize before;
  edited = summarize after;
  inheritedChange = summarize changed;
  trace = builtins.head (trace after target);
  removed = (run { twin = hit; } [ edit ]).issues;
}
