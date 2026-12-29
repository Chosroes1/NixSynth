# A rule sees the current note and returns only the fields it wants to write.
# Keep the pitch range of the offline instruments, including fractional pitches.
{ withDuration, withOnset ? false }:
assert !withOnset || withDuration;
let
  inherit (builtins) attrNames isAttrs isFloat isFunction isInt isString foldl' toJSON;
  number = x: isInt x || isFloat x;
  pitch = x: number x && 0 <= x && x <= 127;
  unit = x: number x && 0 <= x && x <= 1;
  time = import ./time.nix;
  fields = { pitch = true; velocity = true; }
    // (if withDuration then { duration = true; } else {})
    // (if withOnset then { at = true; } else {});
  onset = x: time.valid x && (time.normalize x).num >= 0;
  valid = note: pitch (note.pitch or null) && unit (note.velocity or null)
    && (!withDuration || time.positive (note.duration or null))
    && (!withOnset || onset (note.at or null));
  normalize = note: note
    // (if withDuration then { duration = time.normalize note.duration; } else {})
    // (if withOnset then { at = time.normalize note.at; } else {});
  values = note: builtins.intersectAttrs fields (normalize note);
  text = x: isString x && x != "";
  check = step:
    if !(text (step.id or null) && text (step.name or null)
      && isAttrs (step.params or null) && isFunction (step.apply or null)
      && builtins.isBool (step.bypass or false)
      && (!(step ? version) || (isInt step.version && step.version > 0)))
    then [ { code = "invalid-step"; } ]
    else if step ? valid && !step.valid step.params then [ { code = "invalid-rule-parameters"; } ]
    else [];

  # Called after checking the step, even when bypassed. Test every field
  # before returning a result, so a later constant cannot mask a bad write.
  apply = step: input:
    let
      inherit (step) id name params;
      bypass = step.bypass or false;
      note = normalize input;
      patch = if bypass then {} else step.apply params note;
      unknown = attrNames (removeAttrs patch (attrNames fields));
      next = note // patch;
    in
      if !valid input then
        { issue.code = "invalid-input"; }
      else if !isAttrs patch then { issue.code = "invalid-patch"; }
      else if unknown != [] then { issue = { code = "unsupported-fields"; inherit unknown; }; }
      else if !pitch next.pitch then { issue.code = "invalid-pitch"; }
      else if !unit next.velocity then { issue.code = "invalid-velocity"; }
      else if withOnset && !onset next.at then { issue.code = "invalid-onset"; }
      else if withDuration && !time.positive next.duration then { issue.code = "invalid-duration"; }
      else {
        note = normalize next;
        entry = {
          inherit id name params bypass;
          input = values note;
          output = values next;
          writes = attrNames patch;
        } // (if step ? version then { inherit (step) version; } else {});
      };
  run = steps: note:
    let
      advance = previous: step:
        let
          errors = check step;
          result = apply step previous.note;
        in if errors != [] then throw "Invalid performance step: ${toJSON errors}"
        else if builtins.hasAttr step.id previous.seen then throw "Duplicate step ${step.id}"
        else if result ? issue then throw "Step ${step.id}: ${toJSON result.issue}"
        else {
          inherit (result) note;
          seen = previous.seen // { ${step.id} = true; };
          path = previous.path ++ [ result.entry ];
        };
    in assert valid note;
       removeAttrs (foldl' advance { note = normalize note; path = []; seen = {}; } steps) [ "seen" ];
in {
  inherit run values check apply;
  define = name: apply: id: params: { inherit name apply id params; };
  from = catalog: name: id: params:
    let step = { inherit name id params; inherit (catalog.${name}) version valid apply; };
    in if check step == [] then step else throw "Invalid parameters for ${id} (${name})";
}
