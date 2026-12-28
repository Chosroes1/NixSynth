# 5.4 · 从两条 Nix 规则到最终文件

2026-12-28。接续[旧选区与冲突](005-velocity-session.md)。[求值探针](../../experiments/nixscore/examples/rules/study.nix)让 Nix 负责选区、步骤组合、保存检查、重开和计算路径。[离线对照程序](../../experiments/nixscore/bench_velocity.py)调用现有渲染器、MIDI 导出器和文件回读检查。全程无需声卡。

## 复跑与试听

在仓库根目录用 Bash 运行。每次生成一个新目录，含三组独立的 A、B、差分 WAV、两份会话和两份 MIDI。计时明细和检查结果在 `report.json`。

```bash
p=experiments/nixscore
d=$(python -B "$p/bench_velocity.py" | jq -er .directory)
printf '%s\n' "$d"
jq '{timing, examples: [.pair, .manual, .estuary] | map({target, paths, midi})}' "$d/report.json"
```

也可在本机直接设置 `d=out/velocity-_m3a6w5v` 使用现成结果。先调低音量，以下每行依次播放 A、B 和 B 减 A。前两组取乐句尾部，最后一组从第 27 秒附近开始。最后一个文件特意只保留差异，会比较轻。

```bash
mpv --no-config --volume=30 --start=4.6 "$d"/pair/{A,B,B-minus-A}.wav
mpv --no-config --volume=30 --start=4.6 "$d"/manual/{A,B,B-minus-A}.wav
mpv --no-config --volume=30 --start=27 --end=36 "$d"/estuary/{A,B,B-minus-A}.wav
```

| 目录 | A | B | 人耳判断 |
| --- | --- | --- | --- |
| pair | 0.90 × 0.8 后限制到 0.60 | 先限制到 0.60 再乘 0.8 得 0.48 | 尾奏第四下的变化能否听清，其他音是否稳定 |
| manual | 手调 0.50 放在末尾 | 手调 0.50 先经过两个步骤，得到 0.40 | 作为创作者，希望手调值表示最终力度还是输入 |
| estuary | 0.6408 × 0.8 后限制到 0.45 | 先限制到 0.45 再乘 0.8 得 0.36 | 约 28.56 秒的 D5 变轻后，后面的回声能否辨认 |

每一组内部共享同一增益。前两组按共同峰值定标，《Estuary》保留工程电平和共享反馈。两类工程不可直接按响度比较。没有真实声卡或主观听测结论。

## 文件和声音检查

- 写出 `A.json` 和 `B.json` 后从磁盘取回，配合可信工程各重开两次。结构化引用、来源、力度路径、选区和最终谱面与工程内直接组合一致。短例先在旧谱保存，在插入新句的谱上重开。两版只允许目标音的力度和计算路径变化。
- 44.1 kHz、双声道、24 位 PCM，固定种子 712。前两组 294,000 帧，各复用 14/15 个音，两版都和独立全量渲染逐样本一致。差分覆盖目标音的发声和释放，区间 `[251125,267418)` 外为零。
- [《Estuary》工程](../../experiments/nixscore/examples/rules/estuary.nix)中一条规则覆盖 lead 的 76 个音，另一条只作用于 `lead/home/1/curve/land`。更换顺序只改变交集的一个音。分轨缓存按重叠窗口重算 5 个音，复用其余 450 个。整曲 1,811,643 帧，峰值约 0.219。A 和 B 分别与无缓存的 997 帧分块结果逐样本相等。目标音释放于第 1,317,136 帧结束，浮点差分最后一个非零样本位于第 1,575,103 帧。反馈尾部的非零样本未必可闻。
- 三组均回读实际 WAV，检查格式、有限值、削波、帧数和差分。量化后 B 减 A 与差分 WAV 的最大误差不超过一个 24 位量化单位。检查两次独立生成的 pair 和 estuary 目录，四份会话、四份 MIDI 和六份 WAV 逐字节相等。
- 每组的两个 MIDI 回读后只有一条 note-on 消息的力度不同。480 PPQ 下，短例第 4,920 tick 的 E4 分别为 76 → 61、64 → 51，《Estuary》第 23,760 tick 的 D5 为 57 → 46。这里只验证演奏数据。规则、音色、总线和尾音仍留在 Nix 工程及实验会话里。

## 通过原有入口复核

以下命令使用前面的 `p` 和 `d`，另建导出目录。`cmp` 成功时没有输出。

```bash
s=$p/examples/rules/estuary.nix
python -B "$p/workbench.py" "$s" trace lead/home/1/curve/land | jq '[.steps[] | select(.op=="velocity")]'
t=$(mktemp -d out/export-XXXXXX)
python -B "$p/workbench.py" "$s" render "$t/A.wav"
cmp "$d/estuary/A.wav" "$t/A.wav"
```

这份工程把 Nix 计算过的 `take.score` 交给原有入口。生成记录 `steps` 包含两条力度变换。旧会话的 `velocityPath` 从工程提供的 0.45 开始，属于后续独立编辑。两层分开可以避免再次执行已经应用过的规则。

## 需要把所有路径都返回给调用方吗

本机 Nix 2.36.1、Python 3.14.10、NumPy 2.5.5、SoundFile 0.14.0。以《Estuary》A 为输入，每个场景五轮，轮换测量次序。每次使用新的 Nix 进程。耗时从构造请求到收到解析后的数据，含 JSON 交换，排除音频渲染。大小为对返回值重新紧凑编码的 UTF-8 字节数。会话输入文件另有 25,921 字节。

| 求值输出 | 字节 | 工程内计算中位数 | 重开会话中位数 |
| --- | ---: | ---: | ---: |
| 全部力度与冲突 | 3,303 | 79.88 ms | 83.69 ms |
| 再加一个目标的引用和路径 | 3,644 | 86.65 ms | 77.99 ms |
| 再加 455 个音的引用和路径 | 54,030 | 84.40 ms | 80.56 ms |

三种结果的最终力度一致，单目标路径与全量中对应记录相同。全量解释约为单目标输出的 15 倍。当前数据足以支持按用途选择返回字段，耗时波动不足以说明哪个入口更快。即使只查一个音，仍需核对同组选中的其他成员，避免发布半组成功的结果。暂未增加常驻求值器或额外缓存。

[完整回归入口](../../experiments/nixscore/verify.sh)包含纯 Nix 规则断言、独立随机序列对照、短例实际文件回读和正常工程入口核验。完整多轨渲染及性能测量另用上面的 `bench_velocity.py` 运行。
