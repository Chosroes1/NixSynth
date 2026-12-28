{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  lib = import ./compose.nix;
  inherit (request) selection selected project;
  tools = (import ./load.nix project.path).tools or {};
  # One patch per input, bound in selection order. Returning a list alone is a query.
  apply = transform: { _nixscorePatches = map transform selection; };
  context = { inherit apply lib selection selected project tools; };
in if request.tool != null then apply tools.${request.tool}
   else (import (builtins.toPath request.expression)) context
