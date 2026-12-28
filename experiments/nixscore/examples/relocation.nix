# Compare full-path lookup with an optional independent occurrence key.
# This experiment only reports candidates. It never rewrites the edit.
let
  s = import ../score.nix;
  inherit (import ../edits.nix) resolve trace;
  inherit (builtins) filter head length map;
  verse = pitch: s.pattern "verse" {
    length = 4;
    events.hit = { at = 0; duration = 1; inherit pitch; };
  };
  occurrence = name: token: pitch:
    s.place name (s.mapNotes "occurrence" (v: v // { inherit token; }) (verse pitch));
  group = name: parts: s.place name (s.sequence parts);
  old = s.sequence [ (group "intro" [ (occurrence "C" "one" 69) ]) ];
  ref = { path = [ "intro" "C" ]; pattern = "verse"; event = "hit"; };
  edit = { inherit ref; transpose = 1; };
  original = head (trace (resolve old []) ref);

  inspect = score:
    let
      current = resolve score [ edit ];
      direct = trace current ref;
      # A token belongs to the occurrence. The source event ID is still needed.
      candidates = filter (e:
        e.ref.pattern == ref.pattern && e.ref.event == ref.event
        && e.inherited.token == original.inherited.token
      ) current.events;
      same = direct != [] && (head direct).inherited.token == original.inherited.token;
    in {
      byPath = if current.issues != [] then (head current.issues).code
        else (head direct).inherited.token;
      guarded = if length candidates > 1 then "ambiguous"
        else if same then "matched"
        else if direct != [] then "reused-path"
        else if candidates == [] then "missing"
        else "moved";
      suggested = map (e: e.ref) candidates;
    };
  one = occurrence "C" "one" 69;
  two = occurrence "C" "two" 69;
in builtins.mapAttrs (_: parts: inspect (s.sequence parts)) {
  changedPitch = [ (group "intro" [ (occurrence "C" "one" 72) ]) ];
  renamed = [ (group "intro" [ (occurrence "X" "one" 69) ]) ];
  moved = [ (group "bridge" [ one ]) ];
  replaced = [ (group "intro" [ two ]) ];
  movedAndReplaced = [ (group "intro" [ two ]) (group "bridge" [ one ]) ];
  duplicated = [ (group "intro" [ one ]) (group "bridge" [ one ]) ];
  removed = [];
}
