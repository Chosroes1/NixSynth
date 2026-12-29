{ input }:
let
  args = builtins.fromJSON (builtins.readFile input);
  study = import ./sketch.nix;
  inherit (study) base;
  inherit (import ../../timeline-session.nix) edit preview save;
  original = study.sessions.original;
  apply = s: kind:
    let patch = args.draft.${kind};
    in if !builtins.elem kind [ "meters" "tempos" ] || !builtins.isAttrs patch
       then throw "Expected a meters or tempos patch"
       else builtins.foldl' (prev: id: edit base prev kind id patch.${id}) s (builtins.attrNames patch);
  candidate = if args ? draft then builtins.foldl' apply original (builtins.attrNames args.draft)
    else args.session;
  review = preview base original candidate 8;
in if args.preview or false then review // {
     session = if review.issues == [] then builtins.fromJSON (save base candidate) else null;
   }
   else if args ? session then study.render args.session
   else builtins.mapAttrs (_: s: builtins.fromJSON (save base s)) study.sessions
