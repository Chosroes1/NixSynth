# 第八阶段 · 让一小节摇摆起来

2026-12-29。接续[时值规则](007-articulation.md)。[实验安排与独立对照](008-nixscore-plan.md)使用固定编辑，本文使用可以随原谱重算的 Nix 规则。所有命令从项目根目录运行。

## 8.1 一个音晚弹 1/6 拍

```sh
nix eval --json --file - <<'NIX'
let
  inherit (import ./experiments/nixscore/onset.nix) run from;
  inherit (import ./experiments/nixscore/time.nix) fraction;
  rule = from (import ./experiments/nixscore/examples/onset/functions.nix);
  move = name: rule name "swing" { by = fraction 1 6; };
  half = rule "scaleGate" "half" { factor = fraction 1 2; };
  input = { at = fraction 1 2; duration = fraction 3 8; pitch = 76; velocity = 0.7; };
  play = steps: (run steps input).note;
in {
  A = play [ (move "shift") ];
  B = play [ (move "shiftKeepOff") ];
  moveFirst = play [ (move "shiftKeepOff") half ];
  shortenFirst = play [ half (move "shiftKeepOff") ];
}
NIX
```

[函数表](../../experiments/nixscore/examples/onset/functions.nix)里的 `shift` 只写入起音，`shiftKeepOff` 同时从按键时长中减去偏移。参数 `by` 可为负数，提前起音时后者会延长按键。计算只使用整数或精确分数，每一步都检查起音非负、时长为正。松键始终由起音加时长得到。

| 操作 | 最终起音 | 最终时长 | 最终松键 |
| --- | ---: | ---: | ---: |
| A 保持时长 | 2/3 | 3/8 | 25/24 |
| B 保持松键 | 2/3 | 5/24 | 7/8 |
| B 后时长减半 | 2/3 | 5/48 | 37/48 |
| 时长减半后 B | 2/3 | 1/48 | 11/16 |

最后一行把 3/8 缩短成 3/16，松键已在 11/16 拍。B 保留的是这一步收到的松键。若继续推迟到松键或更晚，这一步会失败，即使后面另有手调时长。

## 8.2 在整谱上选中四个弱拍

```sh
p=experiments/nixscore
nix eval --json --file "$p/examples/onset/ensemble.nix" report
python -B "$p/workbench.py" "$p/examples/onset/estuary.nix" trace glass/home/1/glass-dm-full/step-7 | jq '.steps[-1]'
```

[《Estuary · Swing》](../../experiments/nixscore/examples/onset/ensemble.nix)选取 `glass/home/1` 中约分后分母为 2 的起音。它们恰好位于每拍中间。把这四个音推迟到每拍的 2/3 处，其他 451 个音和 64 拍总长都保持原样。末音 E5 在第 51 又 2/3 拍开始。A 按到第 52 拍之后 1/24 拍，B 在第 52 拍之前 1/8 拍松键。

[起音规则入口](../../experiments/nixscore/onset.nix)沿用前两阶段的函数组合。每一步的选区读取同一份输入谱，函数读取该音上一步的输出。因此第二个选区仍能选到刚移走的弱拍，函数可以依据当前拍位决定是否改动。需要重新选区时，把结果的 `take.score` 交给下一轮。原始引用和事件顺序保持不变，播放前按生效起音排序。

单音 `run` 没有工程长度。整谱 `perform` 以传入的 `score.length` 为界，检查所有输入音和每一步的起音都在 `[0, length)`。需要跨句移动时，先把乐句编排到同一份谱上。松键和释放允许越过终点。某个成员越界会暂停整组及后续相交组。可通过 `explain` 查看问题和候选目标，有冲突时最终拍位为 null，禁止渲染和导出。

## 8.3 重开编辑后，谁还在弱拍上？

```sh
nix eval --json --file experiments/nixscore/examples/onset/reopen.nix report
```

[重开示例](../../experiments/nixscore/examples/onset/reopen.nix)先让 y 在半拍处开始，按住 3/8 拍。把 B 和“平移后手调为 5/24 拍”分别存为数据。两条路径在旧谱上完全同声。

| 修改原型后重开 | 结果 |
| --- | --- |
| 时长改为半拍 | `longer` 按住 1/3 拍，在第 1 拍松键。`longerFixed` 仍在 7/8 拍松键 |
| 交换 x、y 的拍位 | `follow` 跟随原成员 y，移到 1/6 拍。`reselect` 重新按拍位选择，改动的是 x |
| 同一地址换了演奏标记 | `blocked` 报告 `reused-path`，后面的手调也暂停 |

`onset-study-1` 保存具名步骤的版本、参数和成员证据。重开需要原工程及可信函数表。自由闭包可在工程中组合，重开已保存的成员不会重新运行任意选区闭包。普通工程入口默认打开 A，终端在求值后的谱上继续手调。普通 `--session` 和旧规则实验的格式均未改变。

## 8.4 导出、试听与缓存

```sh
p=experiments/nixscore
d=$(python -B "$p/bench_onset.py" | jq -er .directory)
printf '%s\n' "$d/listen.html"
mpv --no-config --volume=30 "$d/preview.wav"
```

先调低音量。`preview.wav` 约 16 秒，依次是原谱、A、B 的拨弦干声。每段第一小节比较弱拍，第二小节恢复均分。再用浏览器打开打印出的页面，播放后按 1、2 切换 A、B，按 3 听 B 减 A。橙色上条为 A，下条为 B。整曲使用原版《Estuary》的乐器，八分音符反馈回声取自 glass 轨，便于检查变化如何延续。原谱混音另存为 `original.wav`。

[离线脚本](../../experiments/nixscore/bench_onset.py)从磁盘重开三版会话，对照直接求值。以 480 PPQ 回读完整 MIDI，按绝对时刻核对全部消息。两版起音各推迟 80 tick，只有 A 的松键也推迟。另测跨音移动、同音重触发时先松键、同轨同音重叠和不可表示拍位的导出拒绝。这些检验针对普通工程导出，未扩展导入 MIDI 的消息重排。

| 最后一个弱拍 | 起音帧 | 松键帧 | 乐器尾部终点 |
| --- | ---: | ---: | ---: |
| 原谱 | 1310279 | 1319820 | 1333050 |
| A | 1314519 | 1324060 | 1337290 |
| B | 1314519 | 1319820 | 1333050 |

- 104 BPM，44.1 kHz，双声道 24 位 PCM，种子 712。三段干声合成的文件与固定编辑对照逐字节相同。整曲 A 与普通工程入口导出的 WAV 也逐字节相同。
- 原谱到 A 的分轨重算区间为 `[1233952, 1337290)`，A 到 B 为 `[1238192, 1337290)`。每次只重算 glass 轨窗口内 10 个音，复用其余 445 个。绝对起止帧分别舍入，因此保持音乐时长的 A 也可能让实际按键帧数改变一帧。
- 反馈总线从第 1216512 帧的历史状态恢复，重建受影响区间直到输出末尾。三版都与无缓存、每块 997 帧的混音逐样本一致。回读差分与 B 减 A 相差不超过一个量化单位。差分延续到约 36.39 秒，非零不代表人耳可辨。
- `isolated/` 单独保存末音 E5。拨弦乐器按整音 RMS 归一化，缩短按键也会改变起音电平。只在单音对照里将 B 补偿约 −0.161 dB，前 5301 帧在浮点容差内一致。差异首次超过 1e-12 的位置是相对第 5302 帧，比 B 松键晚一帧。释放包络的第一点倍率为 1。

[规则断言](../../experiments/nixscore/tests/onset.nix)和[文件与播放测试](../../experiments/nixscore/tests/test_onset.py)已纳入 `experiments/nixscore/verify.sh`。无需本地素材，页面模拟另需 Node。
