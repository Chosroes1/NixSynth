# Direct sample evaluation, including feedback. Small blocks for comparison.
{ input }:
let
  inherit (builtins) elemAt genList foldl' deepSeq floor;
  inherit (builtins.fromJSON (builtins.readFile input)) params rate gate size hz;
  inherit (params) graph;
  abs = x: if x < 0 then -x else x;
  minimum = a: b: if a < b then a else b;
  maximum = a: b: if a > b then a else b;
  sample = bank: node:
    let
      read = key: i: elemAt bank.${key} i;
      x = read node.input;
      lag = floor (node.seconds * rate + 0.5);
      previous = i: back: if i < back then 0.0 else elemAt block (i - back);
      ops = {
        triangle = i:
          let phase = i * (hz * node.ratio / rate);
          in 1.0 - 4.0 * abs (phase - floor phase - 0.5);
        mix = i: (1.0 - node.amount) * read node.a i + node.amount * read node.b i;
        envelope = i:
          let attack = minimum 1.0 (i / (maximum 1.0 (rate * params.attack)));
              decay = 1.0 / (1.0 + i / (params.decay * rate));
              tail = minimum 1.0 (maximum 0.0 (1.0 - (i - gate) / (params.release * rate * 0.5)));
          in x i * attack * decay * tail;
        curve = i:
          let
            last = builtins.length params.curve - 1;
            t = (minimum 1.0 (maximum (-1.0) (x i)) + 1.0) * last * 0.5;
            j = minimum (last - 1) (floor t);
            a = elemAt params.curve j;
            b = elemAt params.curve (j + 1);
          in a + (t - j) * (b - a);
        drive = i: let v = node.gain * x i; in v / (1.0 + abs v);
        smooth = i: node.alpha * x i + (1.0 - node.alpha) * previous i 1;
        echo = i: x i + node.feedback * previous i lag;
      };
      block = genList ops.${node.op} size;
    in deepSeq block (bank // { ${node.id} = block; });
  bank = foldl' sample {} graph.nodes;
in map (id: bank.${id}) graph.outputs
