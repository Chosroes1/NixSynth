# 019.5 · 用 C4、D4 写两小节

用普通键盘写旋律，可以直接在 Nix 表达式中输入音名。以下两个原创示例 Footpath 和 Kite · Four colors 由 ChatGPT（Codex）编写。先准备好[命令行环境](../manual.md#setup)。

## 从空文件开始

在仓库根目录执行。这次只复制[简写函数](../../experiments/nixscore/examples/handwriting/write.nix)和[音符身份实验](../../experiments/nixscore/examples/handwriting/identity.nix)的辅助文件。两个文件都留在新目录中，和自己写的乐谱放在一起。

```sh
cli=experiments/nixscore/workbench.py
src=experiments/nixscore/examples/handwriting
mkdir -p out
d=$(mktemp -d out/notes-XXXXXX)
cp "$src/write.nix" "$src/identity.nix" "$d/"
vim "$d/my.nix"
```

输入下面的工程。第一行旋律都是四分音符，第二行用两个八分音符占一拍。最后的 C4 持续两拍。也可以直接对照[完整文件](../../experiments/nixscore/examples/handwriting/names.nix)。

```nix
{ lib }:
let
  inherit (import ./identity.nix lib) project line note;
  inherit (lib) eighth;
in project {
  id = "footpath";
  title = "Footpath";
  bpm = 108;
  tracks.lead.score = with lib.pitches; line "walk" [
    (note C4 1) (note D4 1) (note E4 1) (note G4 1)
    (note A4 eighth) (note F4 eighth) (note D4 1) (note C4 2)
  ];
}
```

`with lib.pitches;` 让后面的整个乐句都能用音名。这里的 `note` 来自实验文件，省略了事件名。使用[原生函数](../manual/score.md#phrase)时写 `lib.note "first" C4 1`。

在 Vim 中用 `:wq` 保存，在同一终端执行。预期得到八个音，音频含尾音约 4.74 秒。先调低音量。

```sh
p="$d/my.nix"
python -B "$cli" "$p" check
python -B "$cli" "$p" pitches
python -B "$cli" "$p" render "$d/first.wav"
mpv --no-config --volume=25 "$d/first.wav"
```

## 只改需要改变的音

| 想做的修改 | 只需改动的地方 |
| --- | --- |
| 第六个音升半音 | 把 `(note F4 eighth)` 改成 `(note Fs4 eighth)` |
| 想在源文件里用降 G 表示同一个标准键 | 在 `let` 里增加 `Gb4 = lib.pitches.Fs4;`，该音写成 `(note Gb4 eighth)` |
| 只把第一个 D4 升高 25 音分 | 把 `(note D4 1)` 改成 `(note (lib.tuning.cents D4 25) 1)` |

`Gb4` 在此处是作者定义的局部别名。它和 `Fs4` 求值后都得到 66，音高报告都会显示 `Fs4`。这个实验不能表达依调性而异的等音拼写。Nix 中 `#` 会开始行注释，避免把 `F#4` 当作普通标识符。想在 Vim 的注释或字符串里输入升降记号，插入模式按下并松开 `Ctrl-K` 后依次输入 `MX`、`Mb`、`Mx` 可分别得到 ♯、♭、♮。

## 在改谱前对听

也可以保留最初的谱面，用会话单独修改第一个 D4。以下命令以未经修改的示例为输入，避免把同一次微调叠加两遍。

```sh
p="$src/names.nix"
python -B "$cli" "$p" pitch lead/walk/step-2 cents=25 --save "$d/up.json"
python -B "$cli" "$p" --session "$d/up.json" pitches lead/walk/step-2
python -B "$cli" "$p" --session "$d/up.json" listen "$d/listen"
```

打开最后一条命令输出的本地网页。按 1 听原谱，按 2 听修改版，按 3 听差分。注意约 0.56 秒进入的第二个音。后面的 D4 保持原音高。当前例子的[音高报告](../manual/tuning.md#pitches)会列出最近键名 D4、约 297.936 Hz 的基频和 +25 音分的偏移。直接改谱和用会话改这个音得到相同的 WAV。

`step-2` 是临时地址。需要反复插音、改谱时，参见[给一个音补名](019-identity.md)。

<a id="colors"></a>
## 给同一乐句换四种调律

[Four colors](../../experiments/nixscore/examples/handwriting/colors.nix) 把乐句写成接收音名表的 Nix 函数。原表可以直接演奏，`//` 生成只改过部分音名的新表。

```nix
arc = keys:
  let inherit (keys) A4 Cs5 E5 Gs5;
  in line "arc" [
    (note A4 1) (lib.note "third" Cs5 1)
    (note E5 1) (note Gs5 1)
  ];
lifted = lib.pitches // { Cs5 = lib.tuning.cents lib.pitches.Cs5 25; };
```

`arc lib.pitches` 使用普通键位，`arc lifted` 只改变这一遍里所有使用 `Cs5` 的音。若有多个同名音而只想改一次，直接改那一个 `note` 的音高即可。这个方法不自动改变高低八度的同名音。

```sh
p="$src/colors.nix"
python -B "$cli" "$p" pitches lead/pure/arc/third
python -B "$cli" "$p" render "$d/colors.wav"
python -B "$cli" "$p" midi "$d/colors.mid" --bend
mpv --no-config --volume=15 "$d/colors.wav"
```

每遍从 440 Hz 的 A4 开始。听第二个音与 A4 之间的距离。

| 第二个音的起点 | 这一遍的处理 | 实测基频 |
| --- | --- | --- |
| 1 秒 | 普通 Cs5 | 554.365 Hz |
| 5 秒 | Cs5 升 25 音分 | 562.429 Hz |
| 9 秒 | 以 A4 为基准的 5/4 纯律大三度 | 550.000 Hz |
| 13 秒 | A4 上方 350 音分 | 538.584 Hz |

测量使用单泛音拨弦，回读 WAV 中各音起奏后 0.2 至 0.8 秒的正向过零点。四遍使用同一组乐器参数，放置路径不同会影响起音噪声。默认 MIDI 导出会拒绝这段乐谱。上例显式开启了[弯音近似](../manual/pitch.md)，从文件回读 16 个音，按两半音弯音范围换算，最大误差约 0.012 音分。实际播放仍取决于接收设备。

[自动验证](../../experiments/nixscore/tests/test_tuning.py) · [创作原则](../design/authoring.md)
