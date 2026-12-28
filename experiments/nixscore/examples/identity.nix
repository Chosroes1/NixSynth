let
  s = import ../score.nix;
  inherit (import ../edits.nix) resolve;
  # The tag is only an observation aid. Target lookup never sees it.
  phrase = tag: s.pattern "verse" {
    length = 4;
    events.hit = { at = 0; duration = 1; pitch = 69; inherit tag; };
  };
  compare = stable: tags:
    let
      key = i: if stable then builtins.elemAt tags i else toString (i + 1);
      parts = builtins.genList (i: s.place (key i) (phrase (builtins.elemAt tags i)))
        (builtins.length tags);
      result = resolve (s.sequence parts) [ {
        ref = { path = [ (if stable then "C" else "3") ]; pattern = "verse"; event = "hit"; };
        transpose = 1;
      } ];
    in {
      inherit (result) issues;
      changed = map (e: { inherit (e.effective) tag at pitch; })
        (builtins.filter (e: e.edit != null) result.events);
    };
  scenarios = {
    original = [ "A" "B" "C" "D" ];
    inserted = [ "X" "A" "B" "C" "D" ];
    reordered = [ "C" "D" "A" "B" ];
    deleted = [ "A" "B" "D" ];
  };
  pitch = p: edit:
    let result = resolve (s.transpose (p - 69) (phrase "C")) [
      (edit // { ref = { path = []; pattern = "verse"; event = "hit"; }; })
    ];
    in (builtins.head result.events).effective.pitch;
in {
  order = builtins.mapAttrs (_: tags: {
    position = compare false tags;
    named = compare true tags;
  }) scenarios;
  pitch = map (p: {
    inherited = p;
    absolute = pitch p { set.pitch = 70; };
    relative = pitch p { transpose = 1; };
  }) [ 69 72 ];
}
