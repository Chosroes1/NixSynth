# Experimental line adapter. Keep the original write.nix as the control.
lib:
let
  write = import ./write.nix lib;
  inherit (builtins) attrValues concatMap elemAt genList groupBy length sort toJSON;

  # An attribute set loses written order. Only indistinguishable unisons
  # need the ordered form, e.g. chord [ [ "one" C5 ] [ "two" C5 ] ] 1.
  chord = pairs: span:
    let
      entry = i:
        let pair = elemAt pairs i;
        in assert builtins.isList pair && length pair == 2;
           { name = elemAt pair 0; value = elemAt pair 1; };
      entries = genList entry (length pairs);
    in (lib.chord (lib.eventSet entries) span) // {
      voiceOrder = genList (i: { inherit (elemAt entries i) name; value = i; }) (length entries);
    };

  # Give simultaneous voices different attacks. Sort by the musical values
  # before adding metadata so spelling a name cannot change summation order.
  voices = order: group:
    let
      rank = e: order.${e.ref.event} or (toJSON e.value);
      ordered = sort (a: b: rank a < rank b) group;
      attach = i:
        let
          e = elemAt ordered i;
          inherit (e.value) at;
          named = builtins.match "step-[0-9]+" e.ref.event == null;
          meta = {
            handwriting = {
              _type = "nixscore-handwriting-1";
              noiseKey = "${toString at.num}/${toString at.den}#${toString i}";
            };
          } // (if named then { identity.rule = "named"; } else {});
        in if i > 0 && rank e == rank (elemAt ordered (i - 1))
           then throw ''Identical voices need an ordered chord, e.g. chord [ [ "one" C5 ] [ "two" C5 ] ] 1''
           else if e.value ? identity || e.value ? handwriting
           then throw "The identity study needs plain notes without an existing identity or handwriting field"
           else e // { origin = e.origin // meta; value = e.value // meta; };
    in genList attach (length ordered);

  line = name: cells:
    let
      phrase = write.line name cells;
      order = builtins.listToAttrs (concatMap (cell: cell.voiceOrder or []) cells);
      groups = attrValues (groupBy (e: toJSON e.value.at) phrase.events);
      earlier = a: b: lib.time.less (builtins.head a).value.at (builtins.head b).value.at;
    in phrase // { events = concatMap (voices order) (sort earlier groups); };
in write // { inherit line chord; }
