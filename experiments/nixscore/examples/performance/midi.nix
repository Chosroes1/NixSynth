# Keep the original bridge's port, ordering, PPQ and tempo bookkeeping.
# Only paired note-on velocities cross the normalized performance boundary.
{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  raw = import ../../midi.nix { inherit input; };
  inherit (import ../../performance-score.nix) on perform;
  inherit (import ./chain.nix) rule lift touch;
  normalize = e:
    let
      n = e.value;
      value = n // { velocity = n.velocity / 127.0; };
    in if n.kind != "note" then e else e // { inherit value; origin = value; steps = []; };
  encode = e:
    let
      n = e.value;
      integer = builtins.floor (127 * n.velocity + 0.5);
    in if n.kind != "note" then e else
       assert n.velocity > 0 && n.pitch == e.origin.pitch;
       { inherit (e) ref frames; value = n // { velocity = if integer == 0 then 1 else integer; }; };
  scope = e: e.value.pitch >= 60 && e.value.pitch < 72;
  up = on scope lift;
  dynamics = on scope touch;
  down = on scope (rule "lift" "restore" { semitones = -12; });
  # Restore pitch before export to avoid introducing new unison ambiguities.
  # Mark just one member of an existing overlap by its original message ID.
  exception = on (e: e.ref == request.probe.ref)
    (rule "manual" "overlap" { value = request.probe.velocity / 127.0; });
  take = perform {
    score = { inherit (raw) length; events = map normalize raw.events; };
    steps = (if request.swap then [ dynamics up down ] else [ up dynamics down ])
      ++ (if request.probe == null then [] else [ exception ]);
  };
in raw // {
  events = map encode take.score.events;
  members = map (g: builtins.length g.members) take.groups;
}
