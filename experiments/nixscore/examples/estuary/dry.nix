# Keep exactly the same summation order for a dry comparison.
args: (import ./mix.nix args) // { output = "dry"; }
