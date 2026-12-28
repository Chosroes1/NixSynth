# These are project functions. The score evaluator has no built-in list of rules.
let
  unit = x: (builtins.isInt x || builtins.isFloat x) && x >= 0 && x <= 1;
  rule = field: apply: {
    version = 1;
    valid = params: builtins.attrNames params == [ field ] && unit params.${field};
    inherit apply;
  };
in {
  soften = rule "factor" ({ factor }: n: n.velocity * factor);
  cap = rule "limit" ({ limit }: n: if n.velocity > limit then limit else n.velocity);
  manual = rule "value" ({ value }: _: value);
}
