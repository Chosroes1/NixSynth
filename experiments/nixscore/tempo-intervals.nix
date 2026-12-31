# Handwriting experiment. Compile explicit spans to ordinary named markers
# before session edits. Keep supplied positions (including bar bindings).
{ meters, tempos, ramps }:
let
  inherit (builtins) all attrNames filter foldl' head map sort;
  inherit (import ./time.nix) less positive valid;
  meter = import ./meter.nix;
  named = rows: map (id: rows.${id} // { inherit id; }) (attrNames rows);
  plan = meter.plan (named meters);
  grid = if !(all (id: meter.validMeter meters.${id}) (attrNames meters))
         then throw "invalid-meter"
         else if plan.issues != [] then throw (builtins.toJSON plan.issues)
         else meter.build plan.sections;
  locate = id: position:
    let p = grid.resolve position;
    in p.at or (throw "Tempo ${id}: ${p.code}");
  point = id: { position, ... }@value: {
    inherit id value;
    at = locate id position;
  };
  interval = id: { from, to, bpm, axis ? "q" }:
    let at = locate id from; end = locate id to;
    in if id == "" || !(positive bpm && builtins.elem axis [ "q" "seconds" ])
       then throw "Invalid tempo interval '${id}'"
       else if !less at end then throw "Tempo interval '${id}' must finish after it starts"
       else { inherit id at end axis from to bpm; };
  spans = sort (a: b: less a.at b.at) (map (id: interval id ramps.${id}) (attrNames ramps));

  add = points: span:
    let
      inherit (span) id at end axis from to bpm;
      earlier = filter (p: !less at p.at) points;
      previous = foldl' (a: b: if less a.at b.at then b else a) (head earlier) earlier;
      inside = filter (p: less at p.at && !less end p.at) points;
      shared = previous.at == at;
      startId = if shared then previous.id else "${id}-start";
      start = if shared then previous.value else { position = from; bpm = previous.value.bpm; };
      reserved = p: p.id == id || (!shared && p.id == startId);
    in if earlier == [] then throw "Tempo interval '${id}' needs an opening tempo"
       else if builtins.any reserved points then throw "Conflicting marker name in tempo interval '${id}'"
       else if inside != [] then throw "Tempo interval '${id}' contains marker '${(head inside).id}'"
       else if previous.value ? ramp then throw "Tempo interval '${id}' overlaps ramp '${previous.id}'"
       else if shared && previous.value.position != from && !(valid previous.value.position && valid from)
            then throw "Tempo interval '${id}' shares a start with a different position binding"
       else (filter (p: p.id != startId) points) ++ [
         (point startId (start // { ramp = axis; }))
         (point id { position = to; inherit bpm; })
       ];
  result = foldl' add (map (id: point id tempos.${id}) (attrNames tempos)) spans;
in builtins.listToAttrs (map (p: { name = p.id; inherit (p) value; }) result)
