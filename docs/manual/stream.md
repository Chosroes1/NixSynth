# 流式 WAV 与范围试听（可选实验）

普通 Nix 工程沿用原来的乐谱、乐器、时间轴和混音图。长工程可用 `workbench.py` 的 `--stream` 选项检查和导出。终端、普通 `render`、MIDI、A/B 和其他编辑命令仍使用 60 秒限制。

## 导出方法

从仓库根目录执行，按需把 `project` 换成自己的可信工程。每次使用新文件名，父目录须已存在。

```sh
cli=experiments/nixscore/workbench.py
project=experiments/nixscore/examples/crossing.nix
mkdir -p out
d=$(mktemp -d out/stream-XXXXXX)
python -B "$cli" "$project" check --stream
python -B "$cli" "$project" inspect --stream > "$d/score.json"
python -B "$cli" "$project" pitches --stream > "$d/pitches.json"
python -B "$cli" "$project" timings --stream > "$d/timings.json"
python -B "$cli" "$project" timings --summary --stream --bus @bass
python -B "$cli" "$project" render "$d/full.wav" --stream
python -B "$cli" "$project" render "$d/turn.wav" --stream --seconds 58 64
python -B "$cli" "$project" render "$d/tail.wav" --stream --beats 145 end
python -B "$cli" "$project" render "$d/exact.wav" --stream --frames 2557800 2822400
```

可以在工程路径后、子命令前加 `--session 会话.json` 重放已有会话。导出仍检查工程身份和编辑冲突。带[混音图](sound.md#bus)的工程可以加 `--bus 节点名` 或 `--bus @轨道名`。选择总线会重新计算该路径的延迟尾音。

| 范围（任选一种） | 含义 |
| --- | --- |
| `--seconds 58 64` | 从工程开头算起的物理秒数 |
| `--beats 239/2 122` | 以四分音符为单位的绝对拍位，按工程速度表换算，含渐快渐慢 |
| `--frames 2557800 2822400` | 从 0 开始的整数采样帧，左右声道共用一个帧号 |

左端包含、右端不包含。秒数和拍位允许非负整数、小数或分数。两个端点各自换算到最近的帧，正好半帧时取偶数。右端可用 `end` 包含所有保留的尾音。省略范围导出全曲。空区间、倒序、越界都报错。局部片段可以是休止，无额外淡入淡出，在非零波形处切开可能听见短促的咔嗒声。

## 音量与耗时

- 有混音图时按固定输入增益 0.25 合成。普通延迟从所需历史开始计算，有反馈的路径从工程开头重建状态。最后几秒的试听可能仍需接近全曲的计算时间。
- 没有混音图时先分块扫描全曲峰值，再以全曲峰值 0.85 为目标导出指定范围。导出全曲需合成两遍。相同工程和总线下，截取范围沿用全曲音量。
- 先写同目录临时文件，逐块核对量化误差，关闭后重读 WAV。检查通过才以硬链接建立新文件。已有文件和符号链接都不会被替换。输出文件系统需支持硬链接。

成功时标准输出是 JSON。查看 `startFrame`、`stopFrame`、`frames` 和 `totalFrames` 核对范围及完整输出长度。`tailFrames` 只计算混音图尾音。`resumeFrame` 和 `renderedVoices` 对应写出这一遍，包含恢复历史所需的计算。`scannedFrames` 表示另做的峰值扫描。`peak` 与左右声道 `rms` 来自实际文件，`sha256` 覆盖整个 WAV。

## 资源限制

| 对象 | 当前实验值 |
| --- | --- |
| 工程 | 最长 1,200 秒，取谱长和最后一个发声音结束位置的较大值，另加最多 4 秒混音图尾音 |
| 事件 | 最多 32,768 个，含静音事件 |
| 发声 | 每音最多 12 秒，累计最多 7,200 音秒，重叠音分别计时，含踏板和释放 |
| 同时保留的单音波形 | 最多 64 MiB，报告中的 `maxVoiceBytes` 是本次峰值 |

即使只导出一小段，也会检查整份谱的时长和事件预算。`check --stream` 不合成声音，无法预判运行时波形占用、削波或磁盘空间。只检查实际导出范围的输出电平。音频每块 4,096 帧，44.1 kHz、双声道、24 位 PCM。Nix 求值、乐谱元数据、单音计算临时数组和延迟历史另占内存。64 MiB 只限制保留的单音波形。只打开可信工程。

## 示例试听

[Night Crossing](../../experiments/nixscore/examples/crossing.nix) 由 ChatGPT（Codex）原创。沿用上面的变量，先调低音量。

```sh
python -B "$cli" "$project" render "$d/keys.wav" --stream --bus @keys --beats 120 122
cmp "$d/turn.wav" "$d/exact.wav"
mpv --no-video "$d/turn.wav" "$d/keys.wav" "$d/tail.wav"
```

两个范围相同的文件应通过 `cmp`。第一段播放到两秒时，速度从 120 BPM 跳到 80 BPM，再逐渐加速。第二段单独听拨弦声部，起点前已松键，踏板让音延续到第 121 拍，随后释放并留出短暂空白。第三段从最后一次抬踏板开始，直达声退去后只剩回声。可据此判断变速处的停顿是否自然、尾音是否收得太急。

[用户手册](../manual.md#mix) · [实测与复现](../experiments/018-stream.md)
