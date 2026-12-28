import ./rule-session.nix {
  op = "performance";
  rules = import ./performance-score.nix;
}
