{ input }:
let
  request = builtins.fromJSON (builtins.readFile input);
  inherit (request) score changes;
  review = import ./review.nix;
  # First verify identity and apply the existing manual layer. Never replay
  # gestures on a replacement that merely occupies the saved address.
  ordered = builtins.filter (c: c.edit ? gestures) changes;
  key = ref: builtins.toJSON ref;
  byRef = builtins.listToAttrs (map (c: {
    name = key c.edit.ref;
    value = c.edit;
  }) ordered);
  base = review score (map (c: c // { edit = removeAttrs c.edit [ "gestures" ]; }) changes);
  replay = e:
    let
      edit = byRef.${key e.ref} or null;
      report = import ./gestures.nix {
        inherit (e) ref;
        inherit (score) length;
        note = e.effective;
        actions = edit.gestures;
      };
    in if e.edit == null || edit == null then e
    else e // { gestureReport = report; } // (if report.issues != [] then {
      effective = e.inherited;
      edit = null;
      muted = false;
    } else {
      inherit edit;
      effective = e.effective // { inherit (report.output) at duration; };
    });
  events = map replay base.after.events;
in if ordered == [] then review score changes
else base // { after = base.after // {
  inherit events;
  issues = base.after.issues ++ builtins.concatMap (e: e.gestureReport.issues or []) events;
}; }
