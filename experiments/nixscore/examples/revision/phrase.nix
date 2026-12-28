# Original C changes parent. A different occurrence may reuse its old path.
{ lib, slots, count, rule ? "ordinal", layout ? "original", pitch ? 64 }:
let
  inherit (lib) project pulses place occurrence sequence;
  hits = pulses "pulses" { inherit slots count rule pitch; };
  section = parent: token: place parent (sequence [ (place "c" (occurrence token hits)) ]);
  intro = section "intro" "first";
  other = section "intro" "replacement";
  moved = section "bridge" "first";
  outro = section "outro" "last";
  layouts = {
    original = [ intro outro ];
    inserted = [ (section "pre" "new") intro outro ];
    reordered = [ outro intro ];
    gone = [ outro ];
    moved = [ moved outro ];
    replaced = [ other outro ];
    reused = [ other moved outro ];
    copied = [ intro moved outro ];
  };
in project {
  id = "five-to-seven";
  title = "Five to Seven";
  bpm = 108;
  tracks.keys.score = sequence layouts.${layout};
}
