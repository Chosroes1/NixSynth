{ lib, voice ? lib.instrument "pluck" {
    pick = 0.22;
    harmonics = 18;
    attack = 0.002;
    decay = 0.55;
    release = 0.36;
    pan = 0;
  }
}:
lib.project {
  id = "brook-${voice.engine}";
  title = "Brook · ${voice.engine}";
  bpm = 100;
  tracks.lead = {
    instrument = voice;
    score = lib.occurrence "solo" (import ./motif.nix { inherit lib; });
  };
  # Use the same fixed mix input gain for all three solo instruments.
  mix = { tracks, ... }: { nodes = {}; output = tracks.lead; };
}
