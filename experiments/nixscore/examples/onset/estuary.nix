{ lib, version ? "A" }:
let inherit (import ./ensemble.nix) base take;
in base // { score = (take version).score; }
