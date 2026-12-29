# Membership always uses the input score. Validation and note updates belong
# to the particular rule language. Groups commit all their members together.
{ op, apply, read, check ? (_: []), inRange ? null }:
let
  inherit (builtins) attrNames concatMap filter foldl' groupBy hasAttr head length map toJSON;
  pathField = "${op}Path";
  inherit (import ./score.nix) eventSet;
  key = e: toJSON e.ref;
  on = select: step: step // { inherit select; };
  family = { track, pattern, event }: e:
    e.value.track == track && e.ref.pattern == pattern && e.ref.event == event;
  index = rows: eventSet (map (row: { name = key row; value = row; }) rows);
  # Compare two ways of inspecting a conflict. Neither permits playback.
  perform = { score, steps, policy ? "downstream" }:
    let
      original = index score.events;
      # Only onset-aware rules require a bounded input timeline. Check even
      # unselected notes, and validate every intermediate move before commit.
      outside = note: inRange != null && !inRange score.length note;
      invalid = if inRange == null then [] else
        concatMap (e: if e.value.kind == "note" && outside e.value
          then [ { code = "input-outside-score"; inherit (e) ref; } ] else []) score.events;
      unique = eventSet (map (s: { name = s.id; value = true; }) steps);
      advance = state: step:
        let
          inherit (step) id name;
          bypass = step.bypass or false;
          selected = filter (e: e.value.kind == "note" && step.select e) score.events;
          refs = map (e: e.ref) selected;
          upstream = if policy == "downstream" then
            attrNames (groupBy (e: state.blocked.${key e})
              (filter (e: hasAttr (key e) state.blocked) selected))
            else [];
          reported = step.issues or [];
          prior = if reported != [] then reported else check step;
          compute = e:
            let
              previous = state.values.${key e} or { note = e.value; path = []; };
              attempt = builtins.tryEval (apply step previous.note);
              result = if attempt.success then attempt.value else { issue.code = "rule-failed"; };
            in if result ? issue then { issue = result.issue // { inherit (e) ref; }; }
            else if outside result.note then { issue = {
              code = "onset-outside-score"; inherit (e) ref; inherit (result.note) at;
              inherit (score) length;
            }; }
            else {
              inherit (e) ref;
              inherit (result) note;
              path = previous.path ++ [ result.entry ];
            };
          rows = map compute selected;
          failures = if prior != [] || upstream != [] then [] else
            map (r: r.issue) (filter (r: r ? issue) rows);
          issues = map (issue: issue // { inherit id name; }) (prior ++ failures);
          blocked = issues != [] || upstream != [];
          group = {
            inherit id name bypass upstream issues;
            members = refs;
            state = if blocked then "blocked" else if bypass then "bypassed" else "active";
          };
        in {
          values = if blocked then state.values else state.values // (index rows);
          blocked = if !blocked then state.blocked else state.blocked //
            builtins.listToAttrs (map (e: { name = key e; value = id; }) selected);
          groups = state.groups ++ [ group ];
        };
      result = foldl' advance { values = {}; blocked = {}; groups = []; } steps;
      issues = invalid ++ concatMap (g: g.issues) result.groups;
      resolve = e:
        let row = result.values.${key e} or null;
        in {
          inherit (e) ref origin steps;
          inherited = e.value;
          effective = if row == null then e.value else row.note;
          ${pathField} = if row == null then [] else row.path;
          edit = null;
          muted = false;
        };
      after = { inherit (score) length; inherit issues; events = map resolve score.events; };
      # Preserve authoring data (including optional source locations) on re-entry.
      update = e:
        let row = result.values.${key e} or null;
        in if row == null then e else e // {
          value = row.note;
          steps = e.steps ++ map (s: s // { inherit op; }) row.path;
        };
    in
      assert builtins.elem policy [ "downstream" "group" ];
      builtins.seq original (builtins.seq unique {
        inherit after issues;
        inherit (result) groups;
        score = if issues != [] then throw "Unresolved ${op} steps: ${toJSON issues}"
          else score // { events = map update score.events; };
      });

  # Keep masked changes visible. Compare two rule lists on the same source,
  # never equate two revisions just because they reused the same addresses.
  compare = before: after:
    let
      a = before.after;
      b = after.after;
      left = index a.events;
      right = index b.events;
      row = e:
        let old = left.${key e};
        in if old.inherited != e.inherited || old.origin != e.origin || old.steps != e.steps
           then throw "${op} comparison requires a common source at ${key e}"
           else if old.${pathField} == e.${pathField} then []
           else [ {
             inherit (e) ref;
             before = old.${pathField};
             after = e.${pathField};
             input = read e.inherited;
             from = read old.effective;
             to = read e.effective;
             changed = read old.effective != read e.effective;
           } ];
      rows = concatMap row b.events;
    in if a.issues != [] || b.issues != [] then throw "Resolve ${op} conflicts before comparing"
       else if a.length != b.length || attrNames left != attrNames right then
         throw "${op} comparison requires the same score"
       else {
         inherit rows;
         changed = map (r: r.ref) (filter (r: r.changed) rows);
         unchanged = map (r: r.ref) (filter (r: !r.changed) rows);
       };
in {
  inherit on family perform compare;
  trace = take: ref:
    let matches = filter (e: e.ref == ref) take.after.events;
    in if length matches == 1 then head matches else throw "Expected one target: ${toJSON ref}";
}
