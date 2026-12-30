let
  inherit (builtins) attrNames concatMap filter groupBy hasAttr head isAttrs isInt length map toJSON;
  inherit (import ./score.nix) time tuning validateNote;
  # JSON encodes the entire structured reference, including path boundaries.
  key = e: toJSON (e.ref or null);
  pitchEdit = import ./pitch_edit.nix;
  expression = import ./expression.nix;
  numeric = x: isInt x || builtins.isFloat x;
  beat = x: isInt x || (isAttrs x && isInt (x.num or null)
    && isInt (x.den or null) && x.den > 0);
  resolve = score: edits:
    let
      base = groupBy key score.events;
      byTarget = groupBy key edits;
      diagnose = id:
        let
          matches = base.${id} or [];
          group = byTarget.${id};
          edit = head group;
          ref = edit.ref or null;
          value = (head matches).value;
          fields = edit.set or {};
          extra = allowed: attrs: filter (k: !(builtins.elem k allowed)) (attrNames attrs);
          unknown = extra [ "ref" "set" "shift" "transpose" "mute" "pitchEdit" "gainCurve" ] edit
            ++ extra [ "pitch" "duration" "params" "velocity" ] fields;
          pitch = edit.pitchEdit or {};
          pitchIssue = pitchEdit.issue value pitch;
          issue = code: [ { inherit code ref; } ];
        in
        if !isAttrs ref then issue "invalid-reference"
        else if matches == [] then issue "missing-target"
        else if length matches != 1 then issue "ambiguous-target"
        else if length group != 1 then issue "duplicate-edit"
        else if value.kind != "note" then issue "not-a-note"
        else if !(isAttrs fields && isAttrs (fields.params or {})
          && builtins.isBool (edit.mute or false)
          && expression.validGain (edit.gainCurve or null)
          && isAttrs pitch && (!(edit ? pitchEdit) || (pitch != {}
            && extra [ "hz" "degrees" "cents" "motion" ] pitch == []
            && numeric (pitch.hz or 0) && numeric (pitch.cents or 0) && isInt (pitch.degrees or 0)
            && ((pitch.motion or null) == null || (pitch.motion._type or null) == "nixscore-motion-1")))
          && numeric (edit.transpose or 0) && numeric (fields.pitch or 0)
          && numeric (fields.velocity or 0)
          && beat (edit.shift or 0) && beat (fields.duration or 1))
        then issue "invalid-value"
        else if unknown != [] then [ { code = "unknown-field"; inherit ref unknown; } ]
        else if length (filter (x: x) [ (fields ? pitch) (edit ? transpose)
          (pitch ? cents) (pitch ? hz) (pitch ? degrees) ]) > 1 then issue "conflicting-pitch"
        else if edit ? pitchEdit && pitchIssue != null then issue pitchIssue
        else if (fields ? pitch || edit ? transpose) && tuning.tagged (value.pitchSource or null)
          then issue "tuned-pitch-edit"
        else if (time.add value.at (edit.shift or 0)).num < 0 then issue "negative-onset"
        else if fields ? duration && (time.normalize fields.duration).num <= 0 then issue "invalid-duration"
        else [];
      issues = concatMap diagnose (attrNames byTarget);
      blocked = groupBy key issues;
      apply = event:
        let
          id = key event;
          edit = if hasAttr id byTarget && !(hasAttr id blocked) then head byTarget.${id} else null;
          inherited = event.value;
          set = edit.set or {};
          gain = if edit ? gainCurve then {
            touch = (inherited.touch or (expression.touch {})) // { gain = edit.gainCurve; };
          } else {};
          effective = if edit == null then inherited
            else pitchEdit.resolve (validateNote (inherited // set // gain // {
              at = time.add inherited.at (edit.shift or 0);
              pitch = if edit ? transpose then inherited.pitch + edit.transpose else set.pitch or inherited.pitch;
              params = inherited.params // (set.params or {});
            })) (edit.pitchEdit or {});
        in {
          inherit (event) ref origin steps;
          inherit inherited effective edit;
          muted = edit.mute or false;
        };
    in {
      inherit (score) length;
      inherit issues;
      events = map apply score.events;
    };

  playable = result:
    if result.issues != [] then throw "Unresolved edits: ${toJSON result.issues}"
    else {
      inherit (result) length;
      events = map (e: { inherit (e) ref; value = e.effective; })
        (filter (e: !e.muted) result.events);
    };
in {
  inherit resolve playable;
  trace = result: ref: filter (event: event.ref == ref) result.events;
}
