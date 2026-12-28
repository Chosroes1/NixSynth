# Shared arguments for embedded and standalone mix functions.
request: {
  inherit (request) bpm rate;
  tracks = builtins.listToAttrs (map (name: { inherit name; value = "@${name}"; }) request.tracks);
  sum = inputs: { op = "sum"; inherit inputs; };
  gain = amount: input: { op = "gain"; inherit amount input; };
  drive = amount: input: { op = "drive"; inherit amount input; };
  delay = frames: input: { op = "delay"; inherit frames input; };
}
