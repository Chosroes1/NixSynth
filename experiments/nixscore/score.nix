# Composition produces an immutable base score. Apply instance edits at the end.
let
  inherit (builtins) attrNames deepSeq elemAt foldl' genList isString length map;
  time = import ./time.nix;
  tuning = import ./tuning.nix;
  validKey = k: isString k && k != "";
  check = condition: message: if condition then true else throw message;
  number = x: builtins.isInt x || builtins.isFloat x;
  validateNote = note:
    let
      at = time.normalize note.at;
      duration = time.normalize note.duration;
      # Project onto the existing numeric axis for selection and dynamics.
      # Don't let a numeric override silently keep a different sounding Hz.
      tuned = if tuning.tagged (note.pitch or null) then tuning.resolve note.pitch
        else if tuning.tagged (note.pitchSource or null) then
          let resolved = tuning.resolve note.pitchSource;
          in assert check (note.pitch == resolved.pitch) "Replace tuned pitches with a tuning expression";
             resolved
        else {};
    in
    assert check (at.num >= 0 && duration.num > 0) "Invalid onset or duration";
    assert check (builtins.isAttrs (note.params or {})) "Expected note parameters";
    assert check ((tuned ? pitch || number (note.pitch or null)) && (note.kind or "note") == "note") "Expected a pitched note";
    note // tuned // { inherit at duration; kind = "note"; params = note.params or {}; };

  # listToAttrs alone keeps only the first value for a repeated key.
  eventSet = entries:
    let
      byId = builtins.groupBy (item: item.name) entries;
      duplicates = builtins.filter (id: length byId.${id} > 1) (attrNames byId);
    in
    assert check (builtins.all (e: validKey e.name) entries) "Invalid generated event ID";
    assert check (duplicates == []) "Duplicate event IDs: ${builtins.toJSON duplicates}";
    builtins.listToAttrs entries;

  pattern = name: { length, events ? {} }:
    let span = time.normalize length;
    in
    assert check (validKey name && span.num >= 0) "Invalid pattern name or length";
    {
      length = span;
      events = map (id:
        let
          raw = events.${id};
          at = time.normalize raw.at;
          value = if (raw.kind or "note") == "note" then validateNote raw
            else if raw.kind == "midi" && at.num >= 0 then raw // { inherit at; }
            else throw "Unknown event kind or invalid MIDI onset";
        in
        assert check (validKey id) "Empty event ID";
        {
          ref = { path = []; pattern = name; event = id; };
          origin = value;
          inherit value;
          steps = [];
        }
      ) (attrNames events);
    };

  place = key: score: { inherit key score; };
  combine = parallel: parts:
    let
      keys = map (p: p.key) parts;
      unique = builtins.groupBy (k: k) keys;
      # Reuse the previous endpoint. Repeated list concatenation copies all
      # preceding blocks on each pass, even when only the last note is needed.
      blocks = genList (i:
        let
          part = elemAt parts i;
          previous = if i == 0 then time.zero else (elemAt blocks (i - 1)).end;
          offset = if parallel then time.zero else previous;
          end = if parallel then
            (if time.less previous part.score.length then part.score.length else previous)
            else time.add previous part.score.length;
          block = map (e: e // {
            ref = e.ref // { path = [ part.key ] ++ e.ref.path; };
            value = e.value // { at = time.add offset e.value.at; };
            steps = e.steps ++ [ { op = "place"; inherit (part) key; inherit offset; } ];
          }) part.score.events;
        in { inherit end block; }
      ) (length parts);
      # Force endpoints left to right to bound evaluator recursion depth.
      span = foldl' (_: b: deepSeq b.end b.end) time.zero blocks;
    in
    assert check (builtins.all validKey keys && length (attrNames unique) == length keys)
      "Sibling placement keys must be nonempty and unique";
    deepSeq span {
      length = span;
      events = builtins.concatMap (b: b.block) blocks;
    };

  sequence = combine false;
  repeatNamed = keys: score: sequence (map (k: place k score) keys);
  transform = step: f: score: score // {
    events = map (e: e // { value = f e.value; steps = e.steps ++ [ step ]; }) score.events;
  };
  mapNotes = label: f: transform { op = "mapNotes"; inherit label; }
    (v: if v.kind == "note" then validateNote (f v) else v);
  transpose = semitones:
    assert check (number semitones) "Expected numeric semitones";
    transform { op = "transpose"; inherit semitones; }
    (v: if v.kind != "note" then v
      else if tuning.tagged (v.pitchSource or null) then
        v // tuning.resolve (tuning.cents v.pitchSource (100.0 * semitones))
      else v // { pitch = v.pitch + semitones; });
  stretch = factor: score:
    let
      scale = time.multiply factor;
      change = v: v // { at = scale v.at; }
        // (if v.kind == "note" then { duration = scale v.duration; } else {});
    in
    assert check ((time.normalize factor).num > 0) "Stretch must be positive";
    (transform { op = "stretch"; inherit factor; } change score) // { length = scale score.length; };
in {
  inherit time tuning eventSet pattern place sequence repeatNamed mapNotes transpose stretch validateNote;
  par = combine true;
  repeat = count:
    assert check (builtins.isInt count && count >= 0) "Invalid repeat count";
    repeatNamed (genList (i: toString (i + 1)) count);
}
