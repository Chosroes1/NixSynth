# 第十三阶段 · 连续速度和自动化

2026-12-30，13.4–13.5 可选实验。接续[第九阶段的阶梯近似](009-timeline.md)。[Sketch · Curves](../../experiments/nixscore/examples/timeline/curves.nix) 由 ChatGPT（Codex）编写，沿用 Sketch 的乐谱和跨段长音。

```sh
p=experiments/nixscore/examples/timeline/curves.nix
cli=experiments/nixscore/workbench.py
python -B "$cli" "$p" timeline
python -B "$cli" "$p" timeline --cursor 8 --draft - <<'JSON'
{"tempos":{"fall":{"position":{"bar":2},"bpm":120,"ramp":"seconds"}}}
JSON
```

原版 q=4 至 8 按拍从 120 减至 60 BPM，耗时约 2.772589 秒。草稿按秒减速，同一区间耗时 8/3 秒。两版 q=8 至 11 均按秒加速到 120 BPM，耗时 2 秒。长音在 q=6 起音、q=9 松键，分别查表，释放固定 0.3 秒。改速也影响各处的自动化，听觉差异不能全部归因于音长。

## 换算

标记按解析后的拍位排序，左端指定到下一点的变化方式。两端 BPM 为 a、b，区间长 L 个四分音符，x 和 t 从区间起点算。两种模型都要求 BPM 为正。

| 模型 | 经过时间 t(x) | 反解 x(t) |
| --- | --- | --- |
| BPM 随拍位线性，k = (b−a)/L | 60 log1p(kx/a)/k | a expm1(kt/60)/k |
| BPM 随秒数线性，T = 120L/(a+b)，k = (b−a)/T | 120x/(a+√(a²+120kx)) | t(a+kt/2)/60 |

[Python](../../experiments/nixscore/tempo_map.py) 和 [Nix](../../experiments/nixscore/ramp.nix) 各自实现正反解。相等端点退化为恒速，恒速时钟保留原有精确分数和偶数舍入。非线性结果以 10⁻¹² 秒或 q 为表示步长，仍受浮点精度限制。Nix 在渐变后遇到很大的分母乘积时会限制累加精度，避免把数值积分结果同后续有理数相加时溢出。极端 BPM、密集标记和超大有理数尚无普遍误差保证。

## 控制点与渲染

控制点可跟随 q 或固定在绝对秒数。在取整后的控制帧之间，按秒线性插值直接使用帧号，按拍线性插值用时钟将每个绝对帧映射到 q，包括两端控制帧。改速后混用锚点可能相撞或逆序，需修改控制点。保持模式在控制帧直接切换。

[交叉测试](../../experiments/nixscore/tests/test_ramps.py)比较 10 组速度表的 1,570 个位置，含正反向、接近恒速、连续换段和跨段尾部。44.1 kHz 下两边取整帧一致，取整误差至多半帧，时间差小于 10⁻¹² 秒。对同一混音比较 997 帧缓存、4096 帧全量与 127 帧局部跳转，并切换渐变域再切回，逐样本一致。WAV 回读为 320,721 帧，双声道、无非有限值或削波。未做真人听测。

## 13.6 · 导出与回读

在上文变量仍有效的终端中运行以下命令。目录自动新建，保留 WAV、MIDI 和 JSON 报告供比较。试听前调低音量。

```sh
d=$(mktemp -d)
python -B "$cli" "$p" render "$d/curves.wav"
python -B "$cli" "$p" midi "$d/curves.mid" > "$d/midi.json"
python -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["approximation"])' "$d/midi.json"
python -B "$cli" "$p" timeline --cursor 9
```

[导出器](../../experiments/nixscore/midi_export.py)保留原速度标记的 tick。对渐变区间，取到达右端目标时间所需的平均周期，取整为 MIDI 微秒数，并在下一段补偿累计舍入。每段对照区间两端以及瞬时 BPM 等于编码速度的内部位置。两条时间曲线之差在此处导数为零，单调渐变至多有一个这样的内部极值。若误差超过 100 微秒，就在整数 tick 上二分并重试。单 tick 仍超限时拒绝导出。整曲最多生成 8192 个渐变近似段。分段恒速部分仍独立取整。限制针对经过时间，瞬时速度和自动化曲线不会无损传入 MIDI。

| 工程与操作 | 44.1 kHz 双声道 WAV 帧数 | 速度消息数（渐变段数） | 估算最大偏差 | 回读最大偏差 |
| --- | ---: | ---: | ---: | ---: |
| Sketch · Curves 原版 | 320721 | 133（131） | 98.598 μs | 74.894 μs |
| Cut and Count 加入两段渐变、保存重开 | 682733 | 211（210） | 99.308 μs | 94.825 μs |

第二行使用 [Cut and Count](013-meter.md)，在终端依次执行并提交 `:tempo 120 at bar 7 as land`、`:tempo 60 at bar 5 ramp seconds as turn`、`:tempo 120 at q 0 ramp q as start`。用 `:w` 另存会话，导出时在工程路径后加 `--session 会话文件`。

第一行长音的起音、松键、释放结束分别在第 138947、247005、260235 帧。文件回读逐项核对 MIDI 事件与时刻，再用实际速度消息累加各音符起止及文件末尾的时间。示例测试另遍历全部整数 tick，与连续时钟比较。上述误差不包含播放器或声卡延迟。
