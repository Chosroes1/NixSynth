let
  inherit (import ../velocity.nix) define run;
  demo = import ../examples/rules/paths.nix;
  note = { velocity = 0.9; pitch = 64; };
  scale = define "scale" ({ factor }: n: n.velocity * factor);
  first = scale "phrase" { factor = 0.8; };
  second = scale "ending" { factor = 0.5; };
  hand = define "manual" ({ value }: _: value) "exception" { value = 0.5; };
  bad = define "bad" (params: _: params.value) "bad" { value = 2; };
  pitch = define "byPitch" (_: n: if n.pitch == 64 then n.velocity else 0) "pitch" {};
  velocity = steps: (run steps note).velocity;
  rejects = value: !(builtins.tryEval value).success;
  near = a: b: a - b < 1.0e-12 && b - a < 1.0e-12;
  checks = {
    empty = run [] note == { velocity = 0.9; path = []; };
    order = demo.softenThenCap.velocity == 0.6 && demo.capThenSoften.velocity == 0.48;
    inputs = map (s: s.input) demo.capThenSoften.path == [ 0.9 0.6 ];
    parameter = demo.changeFactor.velocity == 0.45
      && (builtins.head demo.changeFactor.path).params == { factor = 0.5; };
    bypass = near demo.bypassCap.velocity 0.72 && (builtins.elemAt demo.bypassCap.path 1).bypass;
    repeated = near (velocity [ first second ]) 0.36
      && map (s: s.id) (run [ first second ] note).path == [ "phrase" "ending" ];
    sharedNote = velocity [ second pitch ] == 0.45;
    manual = velocity [ first hand ] == 0.5 && velocity [ hand first ] == 0.4;
    zero = velocity [ (scale "zero" { factor = 0; }) ] == 0;
    duplicate = rejects (velocity [ first first ]);
    invalidInput = rejects (run [ hand ] { velocity = -1; });
    invalidIntermediate = rejects (velocity [ bad hand ]);
    invalidType = rejects (velocity [ (bad // { params.value = false; }) ]);
    bypassSkipsCall = velocity [ (bad // { bypass = true; }) ] == note.velocity;
  };
  names = builtins.attrNames checks;
  failed = builtins.filter (name: !checks.${name}) names;
in if failed == [] then { passed = builtins.length names; inherit failed; }
   else throw "Failed velocity checks: ${builtins.toJSON failed}"
