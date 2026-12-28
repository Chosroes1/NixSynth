# Unofficial Touhou Project fan arrangement. See README.md for music credits.
{ lib }:
let
  clip = builtins.fromJSON (builtins.readFile ./notes.json);
  voice = import ./voice.nix;
  part = source:
    let
      events = builtins.mapAttrs (_: voice source) clip.parts.${source};
      track = (builtins.head (builtins.attrValues events)).track;
    in lib.place track (lib.pattern source { inherit (clip) length; inherit events; });
in {
  inherit (clip) id bpm;
  title = "月面ツアーへようこそ · ZUN / MIDI KR. Palto47";
  score = lib.par (map part (builtins.attrNames clip.parts));
}
