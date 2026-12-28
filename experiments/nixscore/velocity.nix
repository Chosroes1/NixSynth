# Experimental, pure Nix. The order comes from the list, not from step IDs.
let
  valid = v: (builtins.isInt v || builtins.isFloat v) && v >= 0 && v <= 1;
  run = steps: note:
    let
      advance = previous: step:
        let
          inherit (step) id name params;
          bypass = step.bypass or false;
          input = previous.velocity;
          output = if bypass then input else step.apply params (note // { velocity = input; });
        in
          assert builtins.isString id && id != "";
          assert builtins.isString name && name != "";
          assert builtins.isAttrs params && builtins.isFunction step.apply && builtins.isBool bypass;
          if builtins.hasAttr id previous.seen then throw "Duplicate velocity step ${id}"
          # Force each intermediate result even when the next step ignores it.
          else if step ? valid && !step.valid params then throw "Invalid parameters for ${id} (${name})"
          else if !valid output then throw "Invalid velocity at step ${id} (${name})"
          else {
            velocity = output;
            seen = previous.seen // { ${id} = true; };
            path = previous.path ++ [ ({ inherit id name params bypass input output; }
              // (if step ? version then { inherit (step) version; } else {})) ];
          };
      initial = { inherit (note) velocity; seen = {}; path = []; };
    in assert valid note.velocity;
       removeAttrs (builtins.foldl' advance initial steps) [ "seen" ];
in {
  inherit run;
  define = name: apply: id: params: { inherit name apply id params; };
  # Named definitions are optional. Direct composition still accepts closures.
  from = catalog: name: id: params:
    let rule = catalog.${name};
    in if !rule.valid params then throw "Invalid parameters for ${id} (${name})"
       else { inherit name id params; inherit (rule) version apply valid; };
}
