# Local authoring experiment. Leave lib.note, lib.line and lib.project intact.
lib:
let
  provisional = id: builtins.match "step-[0-9]+" id != null;
  # Keep gate, velocity and source composable until line supplies a name.
  note = pitch: span: { inherit pitch span; };
  line = name: cells:
    lib.line name (builtins.genList (i:
      let cell = builtins.elemAt cells i;
      in if cell ? pitch && !(cell ? notes) then
           (removeAttrs cell [ "pitch" ]) // {
             notes."step-${toString (i + 1)}" = cell.pitch;
           }
         else if builtins.any provisional (builtins.attrNames cell.notes)
         then throw "Names of the form step-N are reserved for unnamed notes"
         else cell
    ) (builtins.length cells));

  # An occurrence would let follow edits trust a step number after insertion.
  checked = score: score // {
    events = map (e:
      if e.value ? occurrence && provisional e.ref.event
      then throw "Name the notes with lib.note before using lib.occurrence (${e.ref.event})"
      else e
    ) score.events;
  };
  # Expand independent tempo and meter options into the existing timeline.
  project = { bpm, tempos ? {}, meters ? {}, ramps ? {}, ... }@args:
    let
      opening = if tempos ? start && builtins.attrNames tempos.start != [ "ramp" ]
                then throw "Use bpm for the opening tempo, and tempos.start.ramp for its curve"
                else { position = 0; inherit bpm; } // (tempos.start or {});
      points = tempos // { start = opening; };
      meter = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
      signatures = { start = meter; } // meters;
      base = removeAttrs args [ "tempos" "meters" "ramps" "bpm" ];
      timing = if args ? timeline then throw "Use lib.project for an explicit timeline"
        else if tempos == {} && meters == {} && ramps == {} then { inherit bpm; }
        else { timeline = {
          meters = signatures;
          tempos = if ramps == {} then points else lib.tempoIntervals {
            inherit ramps; meters = signatures; tempos = points;
          };
        }; };
      result = lib.project (base // timing);
    in result // { score = checked result.score; }
       // (if result ? arrange then { arrange = grid: checked (result.arrange grid); } else {});
in { inherit note line project; }
