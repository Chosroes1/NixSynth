# Optional authoring helpers. Every phrase is an ordinary score.nix value.
let
  s = import ./score.nix;
  expression = import ./expression.nix;
  inherit (s) time;
  inherit (builtins) attrNames concatMap deepSeq div elemAt foldl' genList length map
    stringLength substring;
  inherit (time) fraction;

  # MIDI note numbers, A4 = 69. Cs4 is a valid Nix identifier.
  pitches = builtins.listToAttrs (genList (i: {
    name = (elemAt [ "C" "Cs" "D" "Ds" "E" "F" "Fs" "G" "Gs" "A" "As" "B" ] (i - div i 12 * 12))
      + toString (div i 12 - 1);
    value = i;
  }) 128);

  # Named voices preserve identity when voicings are reordered. The step
  # advances the cursor independently of the optional note gate.
  rest = span: { inherit span; notes = {}; };
  chord = notes: span: { inherit notes span; };
  note = id: pitch: span: chord { ${id} = pitch; } span;
  # Source positions are optional hints, separate from the musical value.
  located = source: item: if item ? events then item // {
    events = map (e: { inherit source; } // e) item.events;
  } else item // { inherit source; };
  line = name: cells:
    let
      # Force the cursor left to right, but assemble entries only once.
      blocks = genList (i:
        let
          cell = elemAt cells i;
          at = if i == 0 then time.zero else (elemAt blocks (i - 1)).end;
          entry = id:
            let raw = cell.notes.${id};
            in {
              name = id;
              source = cell.source or null;
              value = {
                inherit at;
                duration = cell.gate or cell.span;
                velocity = cell.velocity or 0.7;
              } // (if builtins.isAttrs raw && !s.tuning.tagged raw then raw else { pitch = raw; });
            };
        in assert time.less 0 cell.span;
        { end = time.add at cell.span; entries = map entry (attrNames cell.notes); }
      ) (length cells);
      span = foldl' (_: block: deepSeq block.end block.end) time.zero blocks;
      entries = concatMap (block: block.entries) blocks;
      positions = builtins.listToAttrs (map (e: { inherit (e) name; value = e.source; }) entries);
      phrase = s.pattern name { length = span; events = s.eventSet entries; };
    in deepSeq span (phrase // {
      events = map (e: let source = positions.${e.ref.event};
        in if source == null then e else e // { inherit source; }) phrase.events;
    });

  # Grid numbers start at zero. Ordinals start at one. A fixed grid slot,
  # an exact beat and an ordinal need not refer to the same trigger.
  grid = name: { slots, triggers, pitch, rule, span ? 4, gate ? null }:
    let
      event = i:
        let
          t = elemAt triggers i;
          at = time.multiply span (fraction t.slot slots);
          ordinal = i + 1;
          key = {
            ordinal = "hit-${toString ordinal}";
            slot = "slot-${toString t.slot}";
            beat = "beat-${toString at.num}/${toString at.den}";
          }.${rule};
        in assert builtins.isInt t.slot && t.slot >= 0 && t.slot < slots;
        {
          name = key;
          value = {
            inherit at pitch;
            velocity = t.velocity or 0.8;
            duration = if gate == null then time.multiply span (fraction 1 (2 * slots)) else gate;
            identity = { inherit rule; point = { inherit at ordinal; inherit (t) slot; }; };
          };
        };
    in assert builtins.isInt slots && slots > 0 && time.less 0 span;
       assert builtins.elem rule [ "ordinal" "slot" "beat" ];
       s.pattern name { length = span; events = s.eventSet (genList event (length triggers)); };

  rhythm = name: { text, pitch, rule ? "slot", ... }@args:
    let
      slots = stringLength text;
      read = slot:
        let char = substring slot 1 text;
        in if char == "." then [] else [ {
          inherit slot;
          velocity = { X = 0.94; x = 0.7; o = 0.42; }.${char}
            or (throw "Unknown rhythm character '${char}' in ${name} at slot ${toString slot}");
        } ];
    in grid name ((removeAttrs args [ "text" ]) // {
      inherit slots rule; triggers = concatMap read (genList (i: i) slots);
    });
  pulses = name: { slots, count, ... }@args:
    assert builtins.isInt count && count >= 1 && count <= slots;
    grid name ((removeAttrs args [ "count" ]) // {
      triggers = genList (i: { slot = div (i * slots) count; }) count;
    });

  occurrence = token: score:
    assert builtins.isString token && token != "";
    s.mapNotes "occurrence" (v:
      if v ? occurrence then throw "Nested occurrence at ${token}"
      else v // { occurrence = token; }) score;

  # Candidate project adapter, independent of the earlier Lanterns session.
  instrument = engine: params: { inherit engine params; };
  project = { id, title, bpm ? null, timeline ? null, tracks, mix ? null }:
    assert (bpm == null) != (timeline == null);
    assert timeline != null || !builtins.isFunction tracks;
    let
      arrange = grid: arrangeTracks (if builtins.isFunction tracks then tracks grid else tracks);
      initial = (import ./timeline.nix).inspect (timeline // {
        inherit id;
        length = grid: (arrange grid).length;
      });
    in { inherit id title; }
      // (if timeline == null then { inherit bpm; score = arrange null; }
          else { inherit timeline; score = arrange initial.meter; }
            // (if builtins.isFunction tracks then { inherit arrange; } else {}))
      // (if mix == null then {} else { inherit mix; });
  arrangeTracks = tracks:
    let
      part = key:
        let t = tracks.${key};
            voice = t.instrument or (instrument "pluck" {});
            pedal = if t ? sustainPedal then { sustainPedal = expression.pedal t.sustainPedal; } else {};
        in builtins.deepSeq pedal (s.place key (s.mapNotes "track" (v: v // pedal // {
          track = key;
          engine = voice.engine;
          params = { pick = 0.24; pan = 0; decay = 0.3; } // voice.params // v.params;
          velocity = v.velocity or 0.7;
        }) t.score));
    in s.par (map part (attrNames tracks));
in s // {
  inherit (expression) touch;
  # Optional source-level experiment. Projects still store only tempo points.
  tempoIntervals = import ./tempo-intervals.nix;
  inherit located pitches line note rest chord rhythm pulses occurrence project instrument;
  # Sample a waveshaper over [-1,1], including both endpoints and zero.
  transfer = count: f:
    assert builtins.isInt count && count >= 3 && count <= 257 && div count 2 * 2 != count;
    genList (i:
      let y = f (2.0 * i / (count - 1) - 1.0);
      in assert (builtins.isInt y || builtins.isFloat y) && y >= -1 && y <= 1;
         assert i != div count 2 || y == 0;
         y
    ) count;
  whole = 4; half = 2; quarter = 1;
  eighth = fraction 1 2; sixteenth = fraction 1 4; third = fraction 1 3;
}
