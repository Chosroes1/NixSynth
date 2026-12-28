# Keep the two-field experiment and its saved sessions independent.
let
  op = "articulation";
  language = import ./note-rules.nix { withDuration = true; };
  rules = import ./note-score.nix { inherit op language; };
  inherit (import ./time.nix) add;
in language // rules // {
  session = import ./rule-session.nix { inherit op rules; };
  # Absolute endpoints are derived from the note. Never store a second editable clock.
  explain = take: ref:
    let
      report = rules.explain take ref;
      at = (rules.trace take ref).inherited.at;
    in report // {
      timing = if !report.present then null else {
        inherit at;
        originalOff = add at report.input.duration;
        off = if report.output == null then null else add at report.output.duration;
      };
    };
}
