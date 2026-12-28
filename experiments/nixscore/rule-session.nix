# A data-only experiment. Callers provide the trusted project and function table.
{ op, rules }:
let
  inherit (builtins) all any attrNames concatMap elem filter hasAttr head isAttrs isList
    isString length map toJSON;
  inherit (rules) family on perform;
  inherit (import ./score.nix) eventSet;
  review = import ./review.nix;
  format = "${op}-study-1";
  text = x: isString x && x != "";
  fields = expected: x: isAttrs x && attrNames x == expected;
  validRef = ref: fields [ "event" "path" "pattern" ] ref && text ref.event && text ref.pattern
    && isList ref.path && all text ref.path;
  validScope = s: fields [ "event" "pattern" "track" ] s && all text [ s.track s.pattern s.event ];
  number = x: builtins.isInt x || builtins.isFloat x;
  time = t: isAttrs t && builtins.isInt (t.num or null)
    && builtins.isInt (t.den or null) && t.den > 0;
  validMember = m: fields [ "inherited" "ref" ] m && validRef m.ref
    && isAttrs m.inherited && (m.inherited.kind or null) == "note"
    && (let n = m.inherited; in text (n.track or null)
      && number (n.velocity or null) && n.velocity >= 0 && n.velocity <= 1
      && number (n.pitch or null) && time (n.at or null) && n.at.num >= 0
      && time (n.duration or null) && n.duration.num > 0
      && (!(n ? occurrence) || text n.occurrence)
      && (!(n ? identity) || text (n.identity.rule or null)));
  validStep = s:
    fields [ "bypass" "family" "id" "members" "mode" "name" "params" "version" ] s
    && text s.id && text s.name && builtins.isInt s.version && s.version > 0
    && elem s.mode [ "follow" "exact" ] && builtins.isBool s.bypass && isAttrs s.params
    && (s.family == null || validScope s.family) && isList s.members
    && all (m: validMember m && (s.family == null || family s.family {
      inherit (m) ref; value = m.inherited;
    })) s.members;
  check = project: session:
    if !(fields [ "format" "project" "steps" ] session && session.format == format
      && text session.project && isList session.steps && all validStep session.steps)
    then throw "Invalid ${op} study"
    else if project.id != session.project then throw "${op} study belongs to another project"
    else builtins.seq (eventSet (map (s: { name = s.id; value = true; }) session.steps)) session;
  evidence = e: { inherit (e) ref; inherited = e.value; };
  members = score: select: map evidence
    (filter (e: e.value.kind == "note" && select e) score.events);
  watch = scope: step: (on (family scope) step) // { family = scope; };
  capture = project: steps:
    check project {
      inherit format;
      project = project.id;
      steps = map (step:
        if !(step ? version) then throw "Saving step ${step.id} requires a versioned project function"
        else {
          inherit (step) id name version params;
          bypass = step.bypass or false;
          mode = step.mode or "follow";
          family = step.family or null;
          members = members project.score step.select;
        }) steps;
    };

  # Review each group separately. A repeated reference in two different groups
  # is legal, a repeated reference within one group is a conflict.
  inspect = project: catalog: spec:
    let
      inherit (spec) id name version params bypass mode;
      rule = catalog.${name} or null;
      problem =
        if rule == null then "missing-${op}-rule"
        else if rule.version != version then "changed-${op}-rule"
        else if !rule.valid params then "invalid-rule-parameters"
        else null;
      changes = map (basis: { inherit basis mode; edit.ref = basis.ref; }) spec.members;
      within = e: spec.family == null || family spec.family e;
      verify = c:
        if c.code != null then c
        else if c.direct.inherited.track != c.basis.inherited.track
          || !(within { inherit (c) ref; value = c.direct.inherited; })
        then c // { code = "outside-selection"; }
        else c;
      checks = map verify (review project.score changes).checks;
      issues = (if problem == null then [] else [ { code = problem; } ])
        ++ map (c: { inherit (c) code ref; }) (filter (c: c.code != null) checks);
      known = builtins.groupBy (m: toJSON m.ref) spec.members;
      select = e: hasAttr (toJSON e.ref) known;
      added = if spec.family == null then []
        else members project.score (e: within e && !(select e));
    in {
      report = { inherit id name checks added problem; };
      step = {
        inherit id name version params bypass select issues;
        apply = rule.apply;
      };
    };

  reopen = { project, catalog, session, policy ? "downstream" }:
    let
      records = map (inspect project catalog) (check project session).steps;
      take = perform {
        inherit (project) score;
        inherit policy;
        steps = map (r: r.step) records;
      };
    in take // {
      reviews = map (r: r.report) records;
      pending = concatMap (r: if r.report.added == [] then [] else [ r.report.id ]) records;
    };

  # Re-saving a revised layer must not re-select the members on today's score.
  encode = { project, catalog, session }:
    let
      encoded = toJSON (check project session);
      data = builtins.fromJSON encoded;
      restored = reopen { inherit project catalog; session = data; };
    in if data != session || restored.issues != [] then throw "Cannot save an invalid ${op} study"
       else encoded;

  # For the first capture also compare the original closures with the named
  # functions. Equality here is limited to this score and these inputs.
  save = { project, catalog, steps }:
    let
      source = perform { inherit (project) score; inherit steps; };
      session = capture project steps;
      restored = reopen { inherit project catalog session; };
    in if source.issues != [] || source.groups != restored.groups || source.after != restored.after
       then throw "Cannot reproduce these ${op} steps from the project catalog"
       else encode { inherit project catalog session; };

  change = session: id: f:
    if !(any (s: s.id == id) session.steps) then throw "Unknown step ${id}"
    else session // { steps = map (s: if s.id == id then f s else s) session.steps; };
  freeze = session: id: change session id (s: s // { family = null; });
  refresh = { project, catalog, session }: id:
    let
      take = reopen { inherit project catalog session; };
      report = head (filter (r: r.id == id) take.reviews);
      updated = change session id (s: s // { members = s.members ++ report.added; });
      candidate = reopen { inherit project catalog; session = updated; };
    in if take.issues != [] then throw "Resolve existing conflicts before accepting new members"
       else if !(elem id take.pending) then throw "No new members for ${id}"
       else if candidate.issues != [] then throw "Invalid candidate: ${toJSON candidate.issues}"
       else updated;
  # An explicit rebind records fresh evidence for just one member. Remaining
  # conflicts can then be inspected independently on the next reopen.
  retarget = project: session: id: old: ref:
    let
      matches = members project.score (e: e.ref == ref);
      replace = s:
        if length (filter (m: m.ref == old) s.members) != 1 then throw "Expected one existing member"
        else if any (m: m.ref == ref && ref != old) s.members then throw "Already a member"
        else if length matches != 1 then throw "Expected one new target"
        else s // { members = map (m: if m.ref == old then head matches else m) s.members; };
    in check project (change (check project session) id replace);
in {
  inherit watch capture save encode reopen freeze refresh retarget;
}
