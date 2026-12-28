import ./rule-session.nix {
  op = "velocity";
  rules = import ./velocity-score.nix;
}
