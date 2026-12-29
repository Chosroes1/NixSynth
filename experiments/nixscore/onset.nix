# Apply to an assembled timeline. A standalone note has no upper time bound.
let
  op = "onset";
  language = import ./note-rules.nix { withDuration = true; withOnset = true; };
  inherit (import ./time.nix) add less valid;
  rules = import ./note-score.nix {
    inherit op language;
    inRange = length: n: valid n.at && !less n.at 0 && less n.at length;
  };
  endpoints = n: if n == null then null else {
    inherit (n) at;
    off = add n.at n.duration;
  };
in language // rules // {
  session = import ./rule-session.nix { inherit op rules; };
  explain = take: ref:
    let report = rules.explain take ref;
    in report // { timing = {
      before = endpoints report.input;
      after = endpoints report.output;
    }; };
}
