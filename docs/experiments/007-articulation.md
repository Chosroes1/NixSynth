# 第七阶段 · 用 Nix 控制松键

2026-12-28。见[实验安排](007-nixscore-plan.md)。在项目根目录运行。四分音符为一拍。

## 7.1 把一个音缩短一半

```sh
nix eval --json --file - <<'NIX'
let
  inherit (import ./experiments/nixscore/articulation.nix) define run;
  inherit (import ./experiments/nixscore/time.nix) fraction multiply less;
  half = define "half" (_: n: { duration = multiply n.duration (fraction 1 2); });
  accent = define "accent" (_: n:
    if less n.duration (fraction 1 2) then { velocity = 1; } else {});
  input = { pitch = 64; velocity = 0.9; duration = fraction 2 3; };
in run [ (half "short" {}) (accent "stress" {}) ] input
NIX
```

先减半得到 1/3 拍，重音函数读到它比半拍短，力度变成 1。交换两个步骤，最后仍为 1/3 拍，力度保留 0.9。把比较门槛改成 1/3 拍还可以检查严格小于的边界。

[单音求值](../../experiments/nixscore/note-rules.nix)为两代实验共用。[第七阶段入口](../../experiments/nixscore/articulation.nix)开放 `pitch`、`velocity`、`duration`。时值可以写正整数或正整数分子和分母组成的属性集，逐步约分。浮点拍数、零、负数、非法分母和多余字段都被拒绝。写入 `at` 也会失败。保持原有 Nix 整数范围限制。路径记录实际写入的字段，无法由快照推断任意闭包的读取依赖。

[具名函数表](../../experiments/nixscore/examples/articulation/functions.nix)提供比例、上限、下限和固定时值，也可组合原来的移调及力度函数。`limitGate` 在已满足上限时仍写回同值，因此可在解释中看到 `same-value`。

## 7.2 时值、松键与边界

```sh
p=experiments/nixscore
nix eval --json --file "$p/examples/articulation/ensemble.nix" report
python -B "$p/workbench.py" "$p/examples/articulation/estuary.nix" trace lead/home/1/curve/land | jq '.steps[-2:]'
```

[短例](../../experiments/nixscore/examples/articulation/ensemble.nix)沿用前一阶段的三句脉冲，把每句第四个音的基础时值设为 2/3 拍。两条规则都只选尾奏的第四下。单音解释中的 `timing` 给出起音、原始松键和最终松键。最后一项由起音加时值得到，无需额外保存或编辑。

| 工程 | 起音 | A 先减半再限长 | B 先限长再减半 | A / B 松键拍位 |
| --- | ---: | ---: | ---: | --- |
| 短例 E4 | 41/4 | 2/3 → 1/3 → 1/3 | 2/3 → 1/3 → 1/6 | 127/12、125/12 |
| [《Estuary》D5](../../experiments/nixscore/examples/articulation/estuary.nix) | 99/2 | 23/16 → 23/32 → 1/2 | 23/16 → 1/2 → 1/4 | 50、199/4 |

同一轮中的成员选择读输入谱。若选区需要看到缩短后的时值，将上一次的 `take.score` 传给下一轮。在[三连音断言](../../experiments/nixscore/tests/articulation.nix)里，每句一拍，三遍共三拍。第二遍末音持续到第 7/3 拍，第三遍依然在第 2 拍开始。第三遍末音持续到第 11/3 拍。片段长度、松键和乐器尾部各自独立。

## 7.3 原型变了，哪些音还会跟着变？

```sh
p=experiments/nixscore/examples/articulation
nix eval --json --file "$p/reopen.nix" report | jq 'map_values({pending, timing:.tail.timing, steps:[.tail.steps[].status]})'
nix eval --json --file "$p/reopen.nix" report.blocked
```

[会话示例](../../experiments/nixscore/examples/articulation/reopen.nix)保存旧谱中两句的第四个音。新谱把基础时值从 1/3 改成 2/3 拍，前奏按比例从 1/6 变为 1/3 拍。尾奏在减半后判断是否加重，最后手调为 1/4 拍。新增乐句等候接纳。前奏原地址被占用时，整组减半和依赖它的尾奏步骤都暂停，最终松键为 null。显式改指后，替代者仍需单独接纳。

`articulation-study-1` 只保存数据，需与基础谱和可信的具名函数表重开。工程作者更改函数含义时需递增版本。普通闭包可在工程内直接使用。旧实验和终端会话保持原样。可用普通工程入口打开上述《Estuary》A 版，终端的手调作用于规则求值后的谱。

## 7.4 试听与文件验证

```bash
p=experiments/nixscore
d=$(python -B "$p/bench_articulation.py" | jq -er .directory)
printf '%s\n' "$d"/{pair,estuary}/listen.html
```

在浏览器打开其中一页，先调低音量。点击播放，按 1 听 A，按 2 听 B，按 3 单听 B 减 A。橙色上下两条显示两版按键时长。短例听约 5.69 秒的 E4 如何收尾，《Estuary》听约 28.56 秒的 D5 和后续回声。页面默认循环差异附近。可另听起音电平对齐的干声，依次为 A、B、差分。

```bash
mpv --no-config --volume=30 "$d"/pair/isolated/{A,B,B-minus-A}.wav
mpv --no-config --volume=30 "$d"/estuary/isolated/{A,B,B-minus-A}.wav
```

[离线脚本](../../experiments/nixscore/bench_articulation.py)用同一增益输出整曲 A、B 和差分。44.1 kHz 双声道、24 位 PCM，种子 712。回读验证帧数、有限值、削波和差分，量化误差不超过一个量化单位。两次独立生成的 4 份会话、4 份 MIDI 和 12 份 WAV 逐字节相同。普通工程入口渲染的《Estuary》A 与实验文件一致。

| 观察项 | 短例 | 《Estuary》 |
| --- | ---: | ---: |
| MIDI 起音 tick（480 PPQ） | 4920 | 23760 |
| MIDI 松键 tick，A → B | 5080 → 5000 | 24000 → 23880 |
| 起音帧 | 251125 | 1259394 |
| 松键帧，A → B | 259292 → 255208 | 1272115 → 1265755 |
| 乐器尾部终点，A → B | 272522 → 268438 | 1293283 → 1286923 |
| 浮点差分最后一帧 | 272520 | 1588234 |
| 分轨缓存窗口内重算 | 2 / 15 | 3 / 455 |

MIDI 使用绝对 tick 比较，只有一条松键移动。短例在独立单音合成路径上复用 14 个音，分轨缓存还要重算窗口内相邻的一个音。《Estuary》复用 452 个音，反馈令差分越过乐器尾部。两版短例与全量渲染逐样本相同，多轨工程与无缓存 997 帧分块输出逐样本相同。差分非零不代表人耳可辨。

**为什么起音也有差异？** [拨弦乐器](../../experiments/nixscore/pluck.py)以整段单音波形的均方根电平做归一化。改变按键时长会改变归一化系数。两组整曲差分都从起音后第一帧开始。单音对照只对 B 补偿固定增益，短例约 −0.406 dB，多轨目标约 −0.662 dB。补偿后共同按键区间逐样本在浮点容差内一致。差异首次超过 1e-12 的位置分别是相对第 4084 和 6362 帧，均比 B 松键晚一帧。释放包络第一点倍率为 1。这个对照不改变工程乐器或原始混音。

[缓存边界测试](../../experiments/nixscore/tests/test_articulation.py)另把短例目标延长到两拍，再恢复。两次都与冷缓存一致，覆盖原尾部和新尾部的并集。同音重叠在 Nix 和 WAV 中保留，普通工程 MIDI 导出遇到同轨同音重叠或无法精确表示的时值会拒绝。恰好同刻重触发时先松键。若两个有理数时值映射到相同起止帧，分轨可复用。正时值若短到不足一个实际按键帧，当前乐器仍会拒绝渲染。

### 真实 MIDI

```sh
python -B experiments/nixscore/check_articulation_midi.py
```

[本地核查](../../experiments/nixscore/check_articulation_midi.py)使用原有 PPQ 导入配对。只选能整 tick 减半、提前后仍严格晚于同轨上一条消息且后面还有消息的音。这样不会交换同轨事件顺序。Nix 在变换后按原速度表重新计算帧，Python 独立修改预期的相对 tick 并逐消息核对，全部在内存完成。三份素材分别缩短 3680、4599、7702 个音，共检查 56108 条消息。自编测试另含跨变速点、零力度松键、松键力度和同音重叠。这个选区没有覆盖任意改变消息顺序时的重新配对。
