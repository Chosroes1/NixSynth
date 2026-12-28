# Nodes are in dependency order. The two taps share a single filtered voice.
let
  triangle = id: ratio: { inherit id ratio; op = "triangle"; };
  tap = id: seconds: feedback: { inherit id seconds feedback; op = "echo"; input = "body"; };
in {
  nodes = [
    (triangle "root" 1.0)
    (triangle "upper" 2.005)
    { id = "tone"; op = "mix"; a = "root"; b = "upper"; amount = 0.24; }
    { id = "dry"; op = "envelope"; input = "tone"; }
    { id = "edge"; op = "drive"; input = "dry"; gain = 2.8; }
    { id = "body"; op = "smooth"; input = "edge"; alpha = 0.13; }
    (tap "left" 0.031 0.40)
    (tap "right" 0.047 0.36)
  ];
  outputs = [ "dry" "left" "right" ];
}
