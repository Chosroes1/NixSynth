let
  inherit (builtins) head elemAt length;
  inherit (import ../performance.nix) run define;
  inherit (import ../examples/performance/chain.nix) lift touch hand input paths;
  near = a: b: a - b < 1.0e-12 && b - a < 1.0e-12;
  reject = x: !(builtins.tryEval x).success;
  patch = value: define "constant" (_: _: value) "patch" {};
  changed = update: (run [ (patch update) lift hand ] input).note.velocity;
  two = define "exchange" (_: n: { pitch = 100 * n.velocity; velocity = n.pitch / 100.0; }) "both" {};
  rich = input // { track = "keys"; duration = { num = 1; den = 3; }; params.pick = 0.3; };
  result = run [ two ] rich;
  bad = lift // { params.semitones = false; };
  checks = {
    empty = run [] rich == { note = rich; path = []; };
    order = near paths.liftFirst.note.velocity 0.72 && paths.liftLast.note.velocity == 0.9
      && paths.liftFirst.note.pitch == 76 && paths.liftLast.note.pitch == 76;
    readCurrent = (elemAt paths.liftFirst.path 1).input.pitch == 76
      && (head paths.liftLast.path).input.pitch == 64;
    boundary = paths.boundary.note.pitch == 72 && near paths.boundary.note.velocity 0.72;
    bypass = paths.bypass.note == input && (head paths.bypass.path).bypass;
    skipped = (run [ (lift // { bypass = true; apply = _: _: throw "called"; }) ] input).note == input;
    noWrite = (head paths.liftLast.path).writes == [] && !(head paths.liftLast.path).bypass;
    equalWrite = (head (run [ (patch { pitch = 64; }) ] input).path).writes == [ "pitch" ];
    manual = paths.manualFirst.note.velocity == 0.4 && paths.manualLast.note.velocity == 0.5;
    both = result.note == rich // { pitch = 90; velocity = 0.64; }
      && (head result.path).writes == [ "pitch" "velocity" ];
    repeat = (run [ lift (lift // { id = "again"; }) ] input).note.pitch == 88;
    fractional = (run [ (lift // { params.semitones = 0.5; }) ] input).note.pitch == 64.5;
    edges = (run [ (patch { pitch = 127; velocity = 0; }) ] input).note == { pitch = 127; velocity = 0; };
    duplicate = reject (run [ lift lift ] input).note;
    invalidId = reject (run [ (lift // { id = ""; }) ] input).note;
    invalidParameters = reject (run [ bad ] input).note
      && reject (run [ (bad // { bypass = true; }) ] input).note;
    invalidInput = reject (run [ hand ] (input // { velocity = 2; })).note
      && reject (run [] (removeAttrs input [ "pitch" ])).note;
    invalidPitch = reject (changed { pitch = -1; }) && reject (changed { pitch = 128; });
    invalidVelocity = reject (changed { velocity = false; }) && reject (changed { velocity = 1.1; });
    illegal = reject (changed { track = "moved"; }) && reject (changed { at = 0; });
    invalidType = reject (changed 0.8);
    lazyFailure = reject (changed { pitch = 63; velocity = throw "invalid"; });
  };
  names = builtins.attrNames checks;
  failed = builtins.filter (name: !checks.${name}) names;
in if failed == [] then { passed = length names; inherit failed; }
   else throw "Failed performance checks: ${builtins.toJSON failed}"
