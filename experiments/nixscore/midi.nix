# Temporary bridge for checking the model against real PPQ tracks.
{ input, transform ? (score: score) }:
let
  source = builtins.fromJSON (builtins.readFile input);
  s = import ./score.nix;
  edits = import ./edits.nix;
  track = data: s.place data.id (s.pattern "track" {
    inherit (data) length events;
  });
  score = s.par (map track source.tracks);
  resolved = edits.resolve score source.edits;
  result = transform (edits.playable resolved);

  # Preserve track order and within-track source order for same-tick tempo.
  index = builtins.listToAttrs (builtins.genList (i: {
    name = (builtins.elemAt source.tracks i).id; value = i;
  }) (builtins.length source.tracks));
  trackNumber = event: index.${builtins.head event.ref.path};
  earlier = a: b:
    if a.value.at != b.value.at then s.time.less a.value.at b.value.at
    else if trackNumber a != trackNumber b then trackNumber a < trackNumber b
    else a.value.order < b.value.order;
  tempoEvents = builtins.filter (e: (e.value.message.type or "") == "set_tempo") result.events;
  changes = map (e: { inherit (e.value) at; inherit (e.value.message) tempo; })
    (builtins.sort earlier tempoEvents);
  clock = import ./tempo.nix changes;
  # Most messages share a position. Cache conversion by exact beat, while
  # leaving the individual messages and note endpoints distinct.
  timed = map (e: {
    event = e;
    positions = { on = e.value.at; } // (if e.value.kind == "note" then {
      off = s.time.add e.value.at e.value.duration;
    } else {});
  }) result.events;
  key = q: "${toString q.num}/${toString q.den}";
  groups = builtins.groupBy key (builtins.concatMap (e: builtins.attrValues e.positions) timed);
  frames = builtins.mapAttrs (_: values: clock.frame source.rate (builtins.head values)) groups;
  measure = entry: entry.event // {
    frames = builtins.mapAttrs (_: q: frames.${key q}) entry.positions;
  };
in {
  inherit (result) length;
  inherit (source) type ppq rate;
  tracks = map (t: t.id) source.tracks;
  frames = clock.frame source.rate result.length;
  events = map measure timed;
}
