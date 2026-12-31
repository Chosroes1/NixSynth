# 手写时间实验 · 一个渐慢，两种改法

[Footpath · Across the turn](../../experiments/nixscore/examples/handwriting/pace.nix) 是 ChatGPT（Codex）编写的三小节练习。低音 G3 从 q=3 持续到 q=9，经过整段渐慢。上方的三连音能帮助辨认速度变化。q 从 0 开始，每个单位是一个四分音符。

## 先写恒速

在[手写入口](../../experiments/nixscore/examples/handwriting/write.nix)的 `project` 里，恒速只写 `bpm = 120;`。在第二小节突然降到 84，只需加一行。

```nix
tempos.ease = { position = 4; bpm = 84; };
```

如果想从第二小节渐慢到第三小节，用下面任一种写法替换这一行。保留原有的 `bpm`、乐器和音符。

**[区间](../../experiments/nixscore/examples/handwriting/interval.nix)** 适合想好渐变要占哪一段时使用。起点沿用当时的速度。

```nix
ramps.ease = { from = 4; to = 8; bpm = 84; };
```

**[两点](../../experiments/nixscore/examples/handwriting/points.nix)** 适合逐个安排速度标记。起点声明怎样走向下一个点。

```nix
tempos.ease-start = { position = 4; bpm = 120; ramp = "q"; };
tempos.ease = { position = 8; bpm = 84; };
```

区间默认按拍改变 BPM，加 `axis = "seconds";` 改为按秒。两点把 `ramp = "q";` 改为 `ramp = "seconds";`。两种方式都把终点写在谱上。把目标速度提高到 156 就成了渐快。

## 在 Vim 中试改

从仓库根目录执行。三个入口共用同一份谱。示例文件里的 `changes` 只用于把试改的字段传给共用谱，平时可以直接在手写 `project` 里加上面的字段。

```sh
cli=experiments/nixscore/workbench.py
src=experiments/nixscore/examples/handwriting
mkdir -p out
d=$(mktemp -d out/tempo-XXXXXXXX)
cp "$src"/{write,identity,pace,points,interval}.nix "$d/"
for name in pace points interval; do
  python -B "$cli" "$d/$name.nix" timings lead/walk/bridge
  python -B "$cli" "$d/$name.nix" render "$d/$name.wav"
  python -B "$cli" "$d/$name.nix" midi "$d/$name.mid"
done
cmp "$d/points.wav" "$d/interval.wav"
cmp "$d/points.mid" "$d/interval.mid"
vim "$d/pace.nix"
```

两次 `cmp` 都应无输出。将 `pace.nix` 中的 120 改为 108，保存退出。接着运行下面的命令。对听第二小节开头，判断想让速度顺着开头往下走，还是需要先跳回原速。

```sh
for name in interval points; do
  python -B "$cli" "$d/$name.nix" timings lead/walk/step-5
  python -B "$cli" "$d/$name.nix" render "$d/$name-108.wav"
done
mpv --no-config --volume=30 "$d/interval-108.wav" "$d/points-108.wav"
```

## 改谱时的差异

下表的每项都从最初的 120 BPM 示例独立试改。

| 编辑 | 区间 | 两点 |
| --- | --- | --- |
| 只把开头改为 108 | q=4 从 108 开始，q=6 为 96 | q=4 跳回写死的 120，q=6 为 102 |
| 在两个入口都让起点沿用开头变量 | 直接继承 | 开头与起点都引用同一个 Nix 变量，得到与区间相同的 WAV 和 MIDI |
| 插入 `tempos.middle = { position = 6; bpm = 96; };` | 报告 `ease` 包含 `middle`，要先拆分或调整区间 | 渐变提前到 q=6 结束，保持 96 到 q=8，再跳到 84 |
| 结束位置从 8 移至 10 | 改 `to` | 改终点的 `position`，结果相同 |
| 结束位置移至 12 | 到谱尾才达到 84 | 同样允许。普通变速点和换拍点须在曲内 |
| 第二小节换为 3/4 | `to = 8;` 保持原位，`to.bar = 3;` 跟到 q=7 | `position = 8;` 和 `position.bar = 3;` 同理 |

两点可以利用 Nix 自己表达联动。例如把 `points.nix` 的副本改成下面这样。

```nix
{ lib }:
let opening = 108;
in import ./pace.nix {
  inherit lib;
  changes.bpm = opening;
  changes.tempos.ease-start = { position = 4; bpm = opening; ramp = "q"; };
  changes.tempos.ease = { position = 8; bpm = 84; };
}
```

如果以后又在 q=2 加一个速度点，区间会继承新点的速度。上面这个变量仍表示开头速度。

## 看时间落在哪儿

用 [`timings`](../manual/timeline.md#timings) 查看 `lead/walk/bridge`。以下数据以原来的开头速度 120 为准。G3 始终在 1.5 秒起音。乐谱末端不含乐器释放。

| 写法 | G3 松键（秒） | 乐谱末端（秒） |
| --- | ---: | ---: |
| 恒速 120 | 4.500000 | 6.000000 |
| q=4 突降至 84 | 5.571429 | 7.714286 |
| q=4 到 8 按拍渐慢 | 5.092119 | 7.234976 |
| q=4 到 8 按秒渐慢 | 5.067227 | 7.210084 |
| q=4 到 12 按拍渐慢 | 4.768525 | 6.755666 |
| q=4 到 8 按拍渐快到 156 | 4.133710 | 5.287557 |

## 与微分音组合

在 `pace.nix` 的副本里把三连音中的 `(note D4 third)` 改成 `(note (lib.tuning.cents D4 25) third)`。分别检查恒速和渐慢的入口。每份 `timings` 都与微调前相同，`pitches` 只有 `lead/walk/step-9` 变化。撤掉渐慢后，微调仍保留。这个对照用 WAV 试听，默认 MIDI 对微分音有[额外限制](../manual/tuning.md)。

## 实验边界

[区间函数](../../experiments/nixscore/tempo-intervals.nix)在 Nix 求值时把区间按位置排序，生成 `ease-start` 和 `ease` 两个标记。已有同一位置、同一绑定的起点会复用，连续区间可共用端点。从曲首开始可写 `from = 0;`，两点则用 `tempos.start.ramp = "q";` 加一个终点。区间不能倒置、重叠、覆盖已有终点或占用其他标记的名字。

**区间保护只在改 Nix 源文件时生效。** 终端、JSON 草稿和保存的会话编辑的是展开后的[普通时间轴](../manual/timeline.md)。在会话中只改开头速度，已经展开的 q=4 速度仍保留原值。在会话中插入中间点也会把渐变提前结束。想让继承关系随修改重新计算，直接改源文件。两种实验写法暂时并存。
