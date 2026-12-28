{ input }:
let
  s = import ../score.nix;
  pairs = builtins.fromJSON (builtins.readFile input);
  result = pair: {
    sum = s.time.add pair.x pair.y;
    product = s.time.multiply pair.x pair.y;
    less = s.time.less pair.x pair.y;
  };
  cell = s.pattern "cell" {
    length = s.time.fraction 1 3;
    events.hit = { at = 0; duration = 1; pitch = 69; };
  };
  many = s.repeat 12000 cell;
in {
  calculations = map result pairs;
  inherit (many) length;
  last = (builtins.elemAt many.events 11999).value.at;
}
