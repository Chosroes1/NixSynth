# 019.7 · 给同一份谱换音色

目标是听清一个改动带来的效果。先换乐器，再延长释放，最后加一次回声。每一步都用同一段谱、同一条渐慢曲线和相同的混音输入增益。

[Footpath · After the turn](../../experiments/nixscore/examples/handwriting/sound.nix) 由 ChatGPT（Codex）编写，复用[上次的三小节](../../experiments/nixscore/examples/handwriting/pace.nix)。只有主旋律一轨。最后一个 C4 从 q=10 持续到 q=12，最适合观察尾音。

## 先看需要改哪一行

从空文件写谱时，可以直接在 `tracks.lead` 里写 `score`。省略乐器和混音图时用工程的默认拨弦音色。想换成簧片，在 `score` 旁边加一个字段即可。

```nix
instrument = lib.instrument "reed" { attack = 0.012; decay = 3; release = 0.3; };
```

写法与[乐器手册](../manual/sound.md#pluck)相同。下文用 Nix 的函数参数把这行传给共用的 `pace.nix`。平时不必给每个音指定乐器，也不需要为换音色重写旋律。

## 三次对照

在仓库根目录执行。每次新建一个目录，避免覆盖已经导出的 WAV。

```sh
cli=experiments/nixscore/workbench.py
src=experiments/nixscore/examples/handwriting
mkdir -p out
d=$(mktemp -d out/voices-XXXXXXXX)
cp "$src"/{write,identity,pace,sound}.nix "$d/"
vim "$d/sound.nix"
```

在 Vim 里依次输入以下命令。第一份副本把释放改成 0.3 秒，第二份再把拨弦换成簧片。原来的 `sound.nix` 在磁盘上保持不变。

```vim
:%s/release = 0.8/release = 0.3/
:w %:h/short.nix
:%s/"pluck"/"reed"/
:w %:h/reed.nix
:q!
```

回到终端，先各自导出乐器干声。再导出带回声的主输出和单独的回声。

```sh
for name in reed short sound; do
  python -B "$cli" "$d/$name.nix" render "$d/$name.wav" --bus @lead
  python -B "$cli" "$d/$name.nix" midi "$d/$name.mid"
done
python -B "$cli" "$d/sound.nix" render "$d/master.wav"
python -B "$cli" "$d/sound.nix" render "$d/echo.wav" --bus echo
cmp "$d/reed.mid" "$d/short.mid"
cmp "$d/short.mid" "$d/sound.mid"
mpv --no-config --volume=30 "$d"/{reed,short,sound,master}.wav
```

| 顺序 | 改动 | 留意什么 |
| --- | --- | --- |
| `reed.wav` → `short.wav` | 簧片换成拨弦 | 第二小节的三连音。两份文件长短相同 |
| `short.wav` → `sound.wav` | 释放从 0.3 秒改到 0.8 秒 | 听末尾 C4，也比较开头第一个音的电平 |
| `sound.wav` → `master.wav` | 加入延迟半秒、增益 0.35 的回声 | 对照 `echo.wav` 单听回声。回声的时间固定，渐慢后与拍子的关系会变 |

两次 `cmp` 都应无输出。当前 MIDI 不携带这些乐器算法、释放包络和混音图。单独导出没有混音图的项目会按峰值调整增益。这里始终保留混音图，用 `--bus @lead` 听干声，避免比较时无意改变输出增益。

## 从谱尾找到最后一帧

```sh
python -B "$cli" "$d/sound.nix" timings lead/walk/step-13
python -B "$cli" "$d/sound.nix" timings --summary --bus @lead
python -B "$cli" "$d/sound.nix" timings --summary
python -B "$cli" "$d/sound.nix" render "$d/tail.wav" --stream --frames 354342 end
```

[时间摘要](../manual/timeline.md#output-length)以 44,100 Hz 计算。表中帧号是结束边界，下一段从该帧开始。

| 位置 | 帧 | 距曲首约几秒 |
| --- | ---: | ---: |
| 乐谱结束，最后一个 C4 松键并开始释放 | 319062 | 7.235 |
| 释放 0.3 秒的干声结束 | 332292 | 7.535 |
| 释放 0.8 秒的干声结束 | 354342 | 8.035 |
| 0.8 秒释放加上半秒回声的主输出结束 | 376392 | 8.535 |

最后一条命令导出干声结束以后的 22,050 帧，可直接与主输出尾部对照。这段回声已很弱，帧数只能说明分配给它的时间。查看其他作品时，请把 `354342` 换成该工程的 `dryFrames`。如果 `tailFrames` 为零，这个范围为空。

## 哪些修改会跟着走

保留同一份琴谱时，`timings` 里的起音、谱面结束、松键和释放起点都没有变化。延长释放只推后单音的 `voiceEndFrame`。加总线回声只增加输出的 `tailFrames`。踏板、连奏等有各自的时间规则，详见[演奏法](../manual/expression.md)。

在这个使用[身份实验](019-identity.md)的例子里，给具名长音 `lead/walk/bridge` 保存的普通力度修改可以随换乐器保留。给无名音保存的修改遇到乐器参数变化会暂停，报告 `needs-review`。可用 `review` 复核。单独改变混音路由不会改写音符继承值。

## 释放长度和起音电平

在当前拨弦和簧片实现中，单音按整段波形的均方根电平缩放。把释放从 0.3 延长到 0.8 秒后，这份谱第一个拨弦音的前 0.4 秒电平提高约 1.91 dB。开头尚未松键，增益已经发生变化。因此不能把听到的全部差别都归给余音的长短。

本轮实验曾发现省略 `release` 与显式指定 0.3 的波形不同。后续的[默认值修复和单音增益实验](019-gain.md)已统一两者，提供了三种增益算法的对照。

## 再给三连音加微分音

继续用前面建立的副本。用 Vim 打开 `"$d/pace.nix"`，把三连音里的 `(note D4 third)` 改为 `(note (lib.tuning.cents D4 25) third)`。用 `sound.nix` 导出 WAV，原来的渐慢和回声继续生效。与未微调版相比，逐音时间和整首摘要都相同。

本例保持的 G3 与上方旋律重叠。如果要交换 MIDI，当前的 [`--bend` 模式](../manual/pitch.md#midi-弯音近似)要求弯音轨不重叠。可在微调版的同一目录另存以下 `split.nix`，只用于 MIDI。这个例子只有一个 G3，因此可直接根据音高分轨。

```nix
{ lib }:
let
  song = import ./sound.nix { inherit lib; };
  separate = v: if v.pitch == lib.pitches.G3 then v // { track = "held"; } else v;
in (removeAttrs song [ "mix" ]) // {
  score = lib.mapNotes "midi-parts" separate song.score;
}
```

在仓库根目录执行 `python -B "$cli" "$d/split.nix" midi "$d/split.mid" --bend`。使用 ±2 半音的弯音范围时，这个 D4 的数值为 +1024，长音所在通道不受影响。
