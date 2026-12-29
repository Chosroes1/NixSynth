# Optional per-instance layer. Keep motion independent of the tuning anchor.
let
  tuning = import ./tuning.nix;
  scale = note:
    let p = note.pitchSource or null;
    in if tuning.tagged p && builtins.elem p.kind [ "equal" "just" "scale" ]
       then removeAttrs p [ "base" "degree" ] else null;
  resolve = note: change:
    let
      base = if tuning.tagged (note.pitchSource or null) then note.pitchSource else note.pitch;
      anchor =
        if change ? cents then tuning.resolve (tuning.cents base change.cents)
        else if change ? hz then tuning.resolve (tuning.hz change.hz)
        else if change ? degrees then tuning.resolve (base // { degree = base.degree + change.degrees; })
        else {};
      value = note // anchor;
    in if !(change ? motion) then value
       else if change.motion == null then removeAttrs value [ "pitchMotion" ]
       else value // { pitchMotion = change.motion; };
in {
  inherit scale resolve;
  issue = note: change:
    if change ? degrees && scale note == null then "missing-scale"
    else if !(builtins.tryEval (builtins.deepSeq (resolve note change) true)).success
      then "pitch-out-of-range"
    else null;
}
