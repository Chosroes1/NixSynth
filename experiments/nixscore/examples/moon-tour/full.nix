# Keep all source messages and tempo-aware frame bounds for verify_clock.
{ input }:
let
  raw = import ../../midi.nix { inherit input; };
  voice = import ./voice.nix;
  apply = e: if e.value.kind != "note" then e else
    e // { value = voice (builtins.head e.ref.path) e.value; };
in raw // { events = map apply raw.events; }
