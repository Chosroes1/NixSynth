# Project-side helpers for stereo buses. The host still checks the expanded graph.
{
  curve = table: input: { op = "curve"; curve = table; inherit input; };

  # Prefix each insert so two instances can share a graph without sharing state.
  chain = prefix: input: stages:
    builtins.foldl' (prev: stage:
      let name = "${prefix}.${stage.id}";
      in if builtins.hasAttr name prev.nodes then throw "Duplicate insert ${name}"
         else { output = name; nodes = prev.nodes // { ${name} = stage.apply prev.output; }; }
    ) { output = input; nodes = {}; } stages;

  point = at: value: { at = (import ../time.nix).normalize at; inherit value; };
  linear = points: { mode = "linear"; inherit points; };
  hold = points: { mode = "hold"; inherit points; };
  feedback = { frames, amount, tail }: input: {
    op = "delay";
    feedback = amount;
    inherit frames tail input;
  };
}
