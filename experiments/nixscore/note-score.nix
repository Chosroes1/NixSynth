{ op, language, inRange ? null }:
let
  inherit (builtins) any concatMap elem filter groupBy head length;
  inherit (language) apply check values;
  rules = import ./rule-score.nix {
    inherit op apply check inRange;
    read = values;
  };

  # A path contains executed or bypassed steps only. Join it with membership
  # and review evidence to explain absences, including a vanished old target.
  explain = take: ref:
    let
      matches = filter (e: e.ref == ref) take.after.events;
      present = length matches == 1;
      note = head matches;
      reviews = groupBy (r: r.id) (take.reviews or []);
      path = groupBy (s: s.id) (if present then note."${op}Path" else []);
      describe = group:
        let
          inherit (group) id name;
          review = head (reviews.${id} or [ {} ]);
          checks = filter (c: c.ref == ref) (review.checks or []);
          pending = any (m: m.ref == ref) (review.added or []);
          selected = elem ref group.members || checks != [];
          entry = head (path.${id} or [ null ]);
          status =
            if pending then "pending"
            else if !selected then "not-selected"
            else if group.state == "blocked" then "blocked"
            else if entry.bypass then "bypassed"
            else if entry.writes == [] then "no-write"
            else if entry.input == entry.output then "same-value"
            else "changed";
        in { inherit id name status; }
          // (if entry == null then {} else { inherit entry; })
          // (if status != "blocked" then {} else {
            inherit (group) upstream issues;
            candidates = concatMap (c: map (m: m.ref) c.candidates) checks;
          });
      steps = map describe take.groups;
      clean = take.issues == [];
    in if !present && !(any (s: s.status == "blocked") steps) then
         throw "Unknown ${op} target: ${builtins.toJSON ref}"
       else if present && note.inherited.kind != "note" then throw "Expected a note"
       else {
         inherit ref present steps;
         inherit (take) issues;
         input = if present then values note.inherited else null;
         output = if present && clean then values note.effective else null;
       };
in rules // { inherit explain; }
