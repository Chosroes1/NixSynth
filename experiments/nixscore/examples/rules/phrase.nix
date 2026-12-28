# Both alternatives start from the same generator and use the same function.
{ lib, layout, velocity, inSource ? false }:
let
  base = import ../revision/phrase.nix {
    inherit lib layout;
    slots = 16;
    count = 5;
  };
  score = lib.mapNotes "accent" (n: n // { inherit velocity; }) base.score;
  soften = n: n.velocity * 0.8;
  # The source-only example follows the two named occurrences.
  member = token: n: n.occurrence == token && n.identity.point.ordinal == 4;
  tokens = [ "first" "last" ];
  unique = token:
    builtins.length (builtins.filter (e: member token e.value) score.events) == 1;
  change = n: if builtins.any (token: member token n) tokens
    then n // { velocity = soften n; } else n;
in base // {
  id = if inSource then "source-pair" else "session-pair";
  title = if inSource then "Source Pair" else "Session Pair";
  score = if inSource then
    assert builtins.all unique tokens;
    lib.mapNotes "soften pair" change score
  else score;
  tools.soften = n: { velocity = soften n; };
  velocityRules = if inSource then {} else {
    soften = { version = 1; apply = soften; };
  };
}
