# Adapt one voice to the original track's message IDs. Chord members start
# together and release in the same order, even across a bar boundary.
{ lib }:
channel: defaultVelocity: firstOrders: bars:
let
  inherit (builtins) elemAt genList length;
  barEvents = bar:
    let
      add = state: hit:
        let
          size = length hit.keys;
          # Two controllers follow the first clavinet attack in the source.
          controls = if channel == 2 && state.next == 809 then 2 else 0;
          member = i:
            let
              key = elemAt hit.keys i;
              onOrder = state.next + i;
            in {
              name = "m${toString onOrder}";
              value = {
                kind = "note";
                inherit channel onOrder;
                offOrder = onOrder + size + controls;
                offType = "note_off";
                release = 64;
                at = lib.time.fraction (bar * 16 + hit.step) 4;
                duration = lib.time.multiply hit.gate lib.sixteenth;
                pitch = key.pitch or key;
                velocity = key.velocity or defaultVelocity;
                expression = if channel == 2 && controls == 0 then 88 else 127;
              };
            };
        in {
          next = state.next + 2 * size + controls;
          entries = state.entries ++ genList member size;
        };
      initial = { next = elemAt firstOrders bar; entries = []; };
    in (builtins.foldl' add initial (elemAt bars bar)).entries;
in
assert length bars == length firstOrders;
lib.eventSet (builtins.concatLists (genList barEvents (length bars)))
