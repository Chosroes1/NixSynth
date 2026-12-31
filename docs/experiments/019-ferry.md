# 019.10 · 从空白文件写到一首三轨短曲

[《初渡》First Ferry](../../experiments/nixscore/examples/handwriting/ferry.nix) 是 ChatGPT（Codex）编写的原创教学曲。全曲 16 小节，约 37.45 秒。先把两小节的旋律写成能反复使用的函数，之后再加伴奏、音色和变速。从头到尾只需文本编辑器和命令行。环境准备见[手册](../manual.md#setup)。

## 一、只写两小节

从仓库根目录执行。把两个手写辅助文件复制到自己的工作目录。在 Vim 里新建一个空文件。

```sh
cli=experiments/nixscore/workbench.py
src=experiments/nixscore/examples/handwriting
mkdir -p out
d=$(mktemp -d out/ferry-study-XXXXXXXX)
cp "$src"/{write,identity}.nix "$d/"
vim "$d/sketch.nix"
```

输入以下内容。先不用考虑配器、混音和时间轴。

```nix
# First Ferry. Original study by ChatGPT (Codex).
{ lib }:
with lib.pitches;
let
  inherit (import ./identity.nix lib) project note line;
  inherit (lib) eighth rest;

  call = high: line "call" [
    (rest eighth) (note E4 eighth) (note A4 1) (note C5 eighth) (note B4 eighth) (note A4 1)
    (note G4 eighth) (note A4 eighth) (note C5 1) (lib.note "signal" high 1) (note D5 eighth) (note C5 eighth)
  ];
in project {
  id = "first-ferry";
  title = "First Ferry";
  bpm = 104;
  tracks.lead.score = call E5;
}
```

保存退出，用默认拨弦试听。第一次应看到 11 个音，开头有半拍休止。

```sh
python -B "$cli" "$d/sketch.nix" check
python -B "$cli" "$d/sketch.nix" render "$d/sketch.wav"
mpv --no-config --volume=30 "$d/sketch.wav"
```

这里最有用的两行是 `call = high: ...` 和 `tracks.lead.score = call E5;`。前者定义一个只接收一个音高的函数，后者将 E5 传进去。改成 `call D5` 就能试另一个高音。给这个音起名 `signal`，以后就可以凭名字找到它。其余十个音照常用 `note`。

## 二、把句子拼成段落

把[完整工程](../../experiments/nixscore/examples/handwriting/ferry.nix)复制出来。可以在 Vim 里左右对照。想自己从草稿接着写，可以按以下顺序逐段加入。每做完一步就能保存并运行 `check`。

```sh
cp "$src/ferry.nix" "$d/ferry.nix"
vim -O "$d/sketch.nix" "$d/ferry.nix"
```

1. 在草稿的 `inherit (lib)` 中加入 `third rest place sequence instrument` 里尚未引入的名字。把完整版中从 `reply` 到 `melody` 的定义放在 `in project` 之前。将 `tracks.lead.score` 改为 `melody`，就得到 16 小节独奏。
2. 加上 `backing`、`pulse` 和 `ripple` 三个定义。用完整的 `tracks` 替换整行 `tracks.lead.score`。现在三轨同速。把第三次调用暂时写成 `call E5` 就能用普通 MIDI。
3. 加入 `mix`，在同一混音增益下调平衡。最后加 `ramps` 和回归处的微调。各阶段的文件名可自行选择。下面的命令使用复制出来的 `ferry.nix`，只在新副本上试改。

| 小节 | 听什么 | 源码 |
| --- | --- | --- |
| 1–4 | 第一次问答 | `out`、`reply` |
| 5–8 | 主题重来，答句改用三连音并加速 | `again`、`turn` |
| 9–12 | 进入高音区，过渡末尾按秒渐慢 | `crossing` |
| 13–16 | 主题轻声回归，高音微调，最后两小节渐慢到曲末 | `return`、`landing` |

`sequence` 按顺序拼接乐句。`place` 给每次出现起一个独立名称。三个 E5 在乐句内都叫 `signal`，放置路径不同。改 `call` 的函数体会影响三遍。改一次调用的参数只影响那一遍。

```nix
(place "out" (call E5))
(place "again" (level 1.08 (call E5)))
(place "return" (level 0.82 (call (lib.tuning.cents E5 25))))
```

这里摘录的是三次调用。第一次用原力度，第二次稍强，最后一次稍弱并升高 25 音分。单独移除 `lib.tuning.cents` 时保留 `level 0.82`，就能只撤销微调。

## 三、写一份和声，给两个声部用

`backing` 接收演奏函数和末小节。比如 `am = play A2 E3 C4 E4;` 中，传入 `pulse` 时读根音和五度，传入 `ripple` 时从另外几个音里编配分解和弦与双音。两个声部共用 15 小节的和声顺序。末小节用各自的 `ending` 收束。

簧片主旋律偏右，拨弦偏左，低音居中。低音乐器的 `cycle` 描述一个周期。Nix 列表里的负数要加括号，例如 `(-0.45)`。混音只给主旋律加一次固定三分之一秒的回声。渐慢时，回声与拍点的距离会变化。

## 四、导出并检查

```sh
p="$d/ferry.nix"
python -B "$cli" "$p" check
python -B "$cli" "$p" timings --summary
python -B "$cli" "$p" render "$d/ferry.wav"
python -B "$cli" "$p" render "$d/lead.wav" --bus @lead
python -B "$cli" "$p" midi "$d/ferry.mid" --bend
mpv --no-config --volume=30 "$d/ferry.wav"
```

完整工程有 77 个旋律音、78 个拨弦音、31 个低音。按键结束与单音释放分开计算。混音图再预留 14,700 帧的回声，主输出共 1,651,432 帧。混音预算可能包含末尾的静音。

回归的 E5 需要[弯音 MIDI](../manual/pitch.md#midi-弯音近似)。旋律轨保持单音，和弦与低音放在别的通道。普通导出会在这个音拒绝近似。若接收端按 ±2 半音解释弯音，+1024 对应 +25 音分。试听自定义音色和回声请用 WAV。

## 五、只把第二遍的高音弹轻

```sh
target=lead/again/call/signal
python -B "$cli" "$p" trace "$target"
python -B "$cli" "$p" edit "$target" --velocity 0.27 --save "$d/soft.json"
python -B "$cli" "$p" --session "$d/soft.json" listen "$d/compare"
python -B "$cli" "$p" --session "$d/soft.json" render "$d/session.wav"
```

打开 `$d/compare/listen.html`。在约 12.69 秒处切换 A、B。按 3 单听差分，应只有这个 E5 和它的回声。约 3.46 秒和 30.06 秒的另两次演奏保持原样。

也可以纯粹改 Nix。在 Vim 里打开 `"$d/ferry.nix"`，将第二次调用改成下面这一项。

```nix
(place "again" (level 1.08 (call { pitch = E5; velocity = 0.25; })))
```

用 `:w %:h/soft.nix` 另存，再用 `:q!` 退出，保留磁盘上的原稿。函数参数 `high` 也能接收带音高和力度的音符属性集。段落力度随后乘以 1.08，最终得到 0.27。

```sh
python -B "$cli" "$d/soft.nix" render "$d/source.wav" --stream
cmp "$d/session.wav" "$d/source.wav"
```

比较应无输出。两份 WAV 相同，后续修改的意义不同。Nix 写法会跟随段落倍率，按绝对力度保存的会话固定在 0.27。若改动原型，仍需遵守[音符身份复核规则](019-identity.md)。

## 六、分别撤销微调和变速

在独立副本里把 `(call (lib.tuning.cents E5 25))` 改为 `(call E5)`，第三遍回到标准音高，渐快与渐慢都保留。只删除完整的 `ramps` 属性，曲子就回到 104 BPM，三个高音的拍位仍是 6、22、54。用以下命令检查最后一次演奏。

```sh
python -B "$cli" "$p" pitches lead/return/call/signal
python -B "$cli" "$p" timings lead/return/call/signal
```

完整版中回归处的 E5 约为 668.84 Hz，在第 14 小节第三拍起音，距开头约 30.06 秒。试改时可把 `p` 指向改过的副本。微调影响基频，变速影响从拍位换算出来的时间。
