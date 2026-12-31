# 019 · 用 Vim 写 Kite

Kite 是 ChatGPT（Codex）为 NixSynth 编写的原创练习。先用两小节比较写法，再把同一乐句扩成双轨曲子。只需[命令行环境](../manual.md#setup)。[简写函数](../../experiments/nixscore/examples/handwriting/write.nix)只在这个示例目录生效。

## 从空文件开始

在仓库根目录执行。只复制简写函数就能开始，原有示例留作对照。

```sh
cli=experiments/nixscore/workbench.py
src=experiments/nixscore/examples/handwriting
mkdir -p out
d=$(mktemp -d out/kite-XXXXXX)
cp "$src/write.nix" "$d/"
vim "$d/my.nix"
```

在 Vim 里写入下面的内容，用 `:wq` 保存。四分音符占一拍，`eighth` 占半拍。第一个换行处的五个音正好占四拍。

```nix
{ lib }:
let
  inherit (import ./write.nix lib) project line note;
  inherit (lib.pitches) D4 F4 G4 A4 C5;
  inherit (lib) eighth;
in project {
  id = "kite";
  title = "Kite";
  bpm = 108;
  tracks.lead.score = line "arc" [
    (note D4 1) (note F4 eighth) (note A4 eighth) (note C5 1) (note G4 1)
    (note F4 eighth) (note G4 eighth) (note A4 1) (note D4 2)
  ];
}
```

在同一终端里检查并试听。预期有九个音，最后一个 D4 占两拍。导出使用新文件名，避免覆盖旧录音。

```sh
python -B "$cli" "$d/my.nix" check
python -B "$cli" "$d/my.nix" render "$d/first.wav"
mpv --no-config --volume=30 "$d/first.wav"
```

## 每次只加一个想法

重新用 Vim 打开 `"$d/my.nix"`。下面各行可以单独试，也能一起用。

| 想听到的变化 | 编辑位置 | 写法 |
| --- | --- | --- |
| C5 高 25 音分 | 替换原来的 `(note C5 1)` | `(note (lib.tuning.cents C5 25) 1)` |
| 第二小节变慢 | 在 `bpm = 108;` 下面加一行 | `tempos.slow = { position = 4; bpm = 90; };` |
| 只把第一个音弹得轻而短，后面的音照旧进入 | 替换第一个 `(note D4 1)` | `((note D4 1) // { velocity = 0.4; gate = eighth; })` |

```sh
python -B "$cli" "$d/my.nix" inspect
python -B "$cli" "$d/my.nix" render "$d/second.wav"
mpv --no-config --volume=30 "$d/second.wav"
```

只改音高时，第四个音的键位是 72.25，其他音不变。只改速度时，前四拍仍为 108 BPM，此后为 90 BPM，总时长增加约 0.44 秒。拍位从 0 开始。普通无混音工程单独导出时各自调整峰值，比较前半段时也可能听到音量差异。微分音优先用 WAV 检查，[MIDI 另有表示限制](../manual/pitch.md)。

简写函数保留开头的 `bpm`。加后续速度点时自动补齐默认 4/4 拍号。也可以只用 `meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 ]; };` 改成 3/4。拍号变化不会自动重排手写音符。从开头渐变时可用 `tempos.start.ramp = "q";` 加一个终点，也可直接写 `ramps.ease = { from = 0; to = 4; bpm = 90; };`。参见[两种渐变写法](019-time.md)和原生 [`lib.project` 时间轴](../manual/timeline.md)。

## 什么时候给音命名

| 写法 | 第四个音 | 把第一拍拆成两个八分音符后 |
| --- | --- | --- |
| [逐音命名](../../experiments/nixscore/examples/handwriting/named.nix) | `(note "crest" C5 1)`，这里的 `note` 来自 `lib` | 旧修改仍指向 `crest` |
| [不写名字](../../experiments/nixscore/examples/handwriting/sketch.nix) | `(note C5 1)` | 原来的 `step-4` 现在是 A4，旧修改暂停并报告 `needs-review` |
| [混写](../../experiments/nixscore/examples/handwriting/mixed.nix) | 在[主题](../../experiments/nixscore/examples/handwriting/theme.nix)里写 `(lib.note "crest" C5 1)` | 只给这一个音起名，旧修改仍指向它 |

这个对照在拆拍前给 C5 保存了力度 0.31 的局部修改。拆拍后 C5 仍在第 2 拍，继承值相同。若拍位或其他继承值变化，单有事件名也可能需要复核。给已有的无名音补名会改变地址，原有会话需检查并按需重新指定目标。

`step-N` 是本实验保留的临时地址。编号从 1 开始，休止和和弦也各算一步。相同地址和快照无法证明两个音一定同源。给整句套上 `lib.occurrence` 还会使现有跟随规则信任步号，插音后可能改错目标。示例的 `project` 会拦截这种组合。需要这种跟随时，先给句中各音显式命名。直接使用原生 `lib.project` 会绕过这项示例检查。

三种写法得到相同的音符演奏数据，导出的 MIDI 也逐字节相同。默认[拨弦实现](../../experiments/nixscore/pluck.py)用事件地址参与生成起音噪声，三份 WAV 有差异。后续的[音符身份实验](019-identity.md)使用独立入口，演示给一个音补名、确认旧修改的新目标，并保持声音不变。

## 从主题到双轨

把示例复制到刚才的目录，保留自己的 `my.nix`。先听一遍，再用 Vim 修改副本中的 `theme.nix`，另取文件名渲染第二遍。

```sh
cp "$src/theme.nix" "$src/song.nix" "$d/"
python -B "$cli" "$d/song.nix" check
python -B "$cli" "$d/song.nix" render "$d/song.wav"
python -B "$cli" "$d/song.nix" midi "$d/song.mid"
mpv --no-config --volume=30 "$d/song.wav"
```

[编曲](../../experiments/nixscore/examples/handwriting/song.nix)有 24 拍、63 个音。高声部引用主题，低声部用函数生成和弦、休止和三连音。第二遍两个声部都上移五个半音，第三遍回到原调，力度乘 0.7。第 16 拍到第 22 拍按拍渐慢至 84 BPM。延迟支路给高声部增加 0.25 秒回声，修改主题会影响三遍。

另见[创作原则与待讨论问题](../design/authoring.md)和[自动验证](../../experiments/nixscore/tests/test_handwriting.py)。
