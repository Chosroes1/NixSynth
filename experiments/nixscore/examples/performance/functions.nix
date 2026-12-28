# Versioned functions live in the trusted project. Empty patches mean that
# the rule ran and chose to leave this particular note unchanged.
let
  number = x: builtins.isInt x || builtins.isFloat x;
  unit = x: number x && x >= 0 && x <= 1;
  rule = fields: valid: apply: {
    version = 1;
    valid = p: builtins.attrNames p == fields && valid p;
    inherit apply;
  };
in {
  lift = rule [ "semitones" ] (p: number p.semitones && p.semitones >= -127 && p.semitones <= 127)
    (p: n: { pitch = n.pitch + p.semitones; });
  byPitch = rule [ "factor" "threshold" ]
    (p: unit p.factor && number p.threshold && p.threshold >= 0 && p.threshold <= 127)
    (p: n: if n.pitch >= p.threshold then { velocity = n.velocity * p.factor; } else {});
  soften = rule [ "factor" ] (p: unit p.factor) (p: n: { velocity = n.velocity * p.factor; });
  manual = rule [ "value" ] (p: unit p.value) (p: _: { velocity = p.value; });
}
