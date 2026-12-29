# A data-only overlay. Editing a named marker captures its original definition
# once. A null replacement deletes it. No computed position is saved.
let
  inherit (builtins) attrNames concatMap filter isAttrs listToAttrs map mapAttrs toJSON;
  inherit (import ./timeline.nix) inspect;
  format = "timeline-study-1";
  kinds = [ "meters" "tempos" ];
  empty = base: { inherit format; project = base.id; meters = {}; tempos = {}; };
  validate = base: session:
    let
      valid = kind: isAttrs session.${kind} && builtins.all (id:
        let e = session.${kind}.${id};
        in id != "" && isAttrs e && attrNames e == [ "after" "before" ]
          && (isAttrs e.before || e.before == null) && (isAttrs e.after || e.after == null)
          && e.before != e.after
      ) (attrNames session.${kind});
    in if !(isAttrs session && attrNames session == attrNames (empty base)
      && session.format == format && session.project == base.id && builtins.all valid kinds)
    then throw "Invalid timeline study or project" else session;
  edit = base: session: kind: id: after:
    let
      old = (validate base session).${kind};
      before = old.${id}.before or (base.${kind}.${id} or null);
      changes = if before == after then removeAttrs old [ id ]
        else old // { ${id} = { inherit before after; }; };
    in assert builtins.elem kind kinds;
       validate base (session // { ${kind} = changes; });
  reopen = base: session:
    let
      data = validate base session;
      conflicts = concatMap (kind: concatMap (id:
        let expected = data.${kind}.${id}.before;
            current = base.${kind}.${id} or null;
        in if expected == current then [] else
          [ { code = "changed-marker"; inherit kind id expected current;
              inherit (data.${kind}.${id}) after; } ]
      ) (attrNames data.${kind})) kinds;
      apply = kind:
        let values = base.${kind} // mapAttrs (_: e: e.after) data.${kind};
        in removeAttrs values (filter (id: values.${id} == null) (attrNames values));
      candidate = base // { meters = apply "meters"; tempos = apply "tempos"; };
      result = inspect candidate;
      blocked = throw "Conflicting markers: ${toJSON conflicts}";
    in if conflicts == [] then result else
      { issues = conflicts; meter = blocked; clock = blocked; report = blocked; };
  # Compare resolved locations too. A meter edit can move a tempo marker
  # without changing its definition. The cursor stays at a musical position.
  preview = base: current: draft: cursor:
    let
      before = reopen base current;
      after = reopen base draft;
      index = rows: listToAttrs (map (row: { name = row.id; value = row; }) rows);
      diff = field:
        let
          a = index before.report.${field};
          b = index after.report.${field};
        in concatMap (id:
          let old = a.${id} or null; new = b.${id} or null;
          in if old == new then [] else [ { inherit id old new; } ]
        ) (attrNames (a // b));
      point = state: {
        location = state.meter.locate cursor;
        seconds = state.clock.seconds cursor;
      };
    in {
      inherit (after) issues;
      changes = if after.issues != [] || before.issues != [] then null else {
        meters = diff "signatures";
        tempos = diff "speeds";
        cursor = { old = point before; new = point after; };
      };
      previousIssues = before.issues;
    };
  save = base: session:
    let text = toJSON (validate base session);
        restored = builtins.fromJSON text;
    in if restored == session && (reopen base restored).issues == [] then text
       else throw "Cannot save unresolved timeline";
in { inherit empty edit reopen preview save; }
