{ input }:
let request = builtins.fromJSON (builtins.readFile input);
in import ./review.nix request.score request.changes
