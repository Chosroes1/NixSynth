# Independent routing experiment. Only the score supplies track names.
{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  patch = import (builtins.toPath request.path);
in patch (import ./dsp/routes.nix request)
