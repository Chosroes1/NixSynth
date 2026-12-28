# NixSynth instruments for KR. Palto47's MIDI. No notes or samples in this file.
source: note:
let
  sound = track: engine: level: pan: params: {
    inherit track engine level;
    params = { inherit pan; pick = 0.23; decay = 0.32; release = 0.22; } // params;
  };
  brass = track: level: pan: sound track "reed" level pan {
    harmonics = 11; attack = 0.009; decay = 1.1; release = 0.21; pick = 0.135;
  };
  kit = track:
    if builtins.elem note.pitch [ 35 36 ] then
      sound track "kick" 0.65 0 { decay = 0.085; release = 0.13; pick = 0.13; }
    else if builtins.elem note.pitch [ 34 38 40 48 50 ] then
      sound track "snare" 0.36 0.08 { decay = 0.065; release = 0.12; pick = 0.32; }
    else sound track "hat" 0.16 0.25 {
      decay = if note.pitch == 42 then 0.024 else 0.08; release = 0.09; pick = 0.10;
    };
  voices = {
    track-1 = sound "piano" "pluck" 0.36 (-0.15) { harmonics = 13; decay = 0.54; };
    track-2 = sound "strings" "reed" 0.32 0.14 {
      harmonics = 7; attack = 0.08; decay = 3.0; release = 0.42;
    };
    track-3 = sound "clav" "pluck" 0.24 0.28 { harmonics = 9; decay = 0.12; pick = 0.16; };
    track-4 = sound "rock" "pluck" 0.52 (-0.48) { harmonics = 6; decay = 0.44; };
    track-5 = sound "jazz" "pluck" 0.48 0.48 { harmonics = 5; decay = 0.55; pick = 0.31; };
    track-6 = brass "lead" 0.86 (-0.12);
    track-7 = brass "reply" 0.52 0.26;
    track-8 = sound "synth" "reed" 0.46 (-0.24) { harmonics = 6; attack = 0.016; decay = 0.8; };
    track-9 = kit "drums";
    track-10 = kit "kick";
  };
  voice = voices.${source};
in note // {
  inherit (voice) track engine params;
  velocity = voice.level * note.velocity / 127.0 * note.expression / 127.0;
}
