# Same Sketch by ChatGPT (Codex), with a long bell over both tempo boundaries.
let
  lib = import ../../compose.nix;
  inherit (lib.time) normalize zero;
  inherit (import ../../edits.nix) resolve;
  inherit (import ../../timeline-session.nix) empty edit reopen;
  song = import ../sketch.nix { inherit lib; };
  base = {
    id = "sketch-time";
    inherit (song.score) length;
    meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
    tempos = {
      start = { position = 0; bpm = 120; };
      slow = { position.bar = 3; bpm = 60; };
    };
  };
  original = empty base;
  three = { bar = 2; denominator = 4; groups = [ 1 1 1 ]; };
  follow = edit base original "meters" "turn" three;
  fix = s: edit base s "tempos" "slow" { position = 8; bpm = 60; };
  fixed = fix follow;
  sessions = { inherit original fixed follow; pinned = fix original; };
  target = { path = [ "bells" "b" ]; pattern = "water"; event = "glint"; };
  hand = [ { ref = target; set.duration = 3; } ];
  # Only the opt-in generation rule reads the meter. Hand edits stay by ref.
  prepare = take: accent:
    let score = if !accent then song.score else lib.mapNotes "downbeat" (v:
          let p = take.meter.locate v.at;
          in if p.beat == 1 && p.offset == zero then v // { velocity = 0.9; } else v
        ) song.score;
    in resolve score hand;
  take = session: reopen base session;
  describe = session:
    let t = take session; c = t.clock;
    in {
      bars = map (b: b.start) (t.meter.bars base.length);
      slow = builtins.elemAt t.report.speeds 1;
      frames = c.bounds 44100 { at = 6; duration = 3; };
      cursor = { location = t.meter.locate 8; seconds = c.seconds 8; };
      accents = map (e: e.ref) (builtins.filter (e: e.effective.velocity == 0.9)
        (prepare t true).events);
    };
  render = session:
    let
      t = take session;
      after = prepare t false;
      clock = t.clock;
      point = at: value: { at = normalize at; inherit value; };
    in {
      title = "Sketch - Time";
      tracks = [ "bells" ];
      inherit after;
      timeline = t.report;
      frames = map (e: clock.bounds 44100 e.effective) after.events;
      mix = {
        output = "gain";
        nodes.gain = {
          op = "gain"; input = "@bells";
          amount = { mode = "linear"; points = [ (point 0 1) (point 8 0.7) (point 12 1) ]; };
        };
      };
    };
in {
  inherit base sessions take target prepare render;
  report = builtins.mapAttrs (_: describe) sessions;
}
