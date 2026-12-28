# 12 · 用完整工程验证试听与导出

2026-12-28。以[《Estuary · Enamel》](../../experiments/nixscore/examples/estuary/production.nix)为例。它保留原谱 8 轨、455 个音和 104 BPM，为 glass 轨换用 [Enamel](010-components.md)，给 lead 和 reply 的返回加入同一函数构造的效果器。[混音与状态复用](011-project-mix.md)仍为实验接口。

## 最短的人耳验证

先调低音量。以下命令会在本地创建新目录并导出 24 位 WAV。最后一行才开始播放。Porcelain 用同一段旋律演奏三遍，中间一次移调。第一份只听乐器本身，第二份加入延迟，第三份单听返回。听第二遍旋律的回声是否比第一遍突出，是否盖过后续高音，最后一次是否自然消退。

```sh
mkdir -p out
d=$(mktemp -d out/production-XXXXXX)
p=experiments/nixscore
s=$p/examples/porcelain.nix
python -B "$p/workbench.py" "$s" render "$d/bells.wav" --bus @bells
python -B "$p/workbench.py" "$s" render "$d/mix.wav"
python -B "$p/workbench.py" "$s" render "$d/return.wav" --bus return
mpv --no-config --volume=35 "$d/bells.wav" "$d/mix.wav" "$d/return.wav"
```

Porcelain 以半拍为间隔反馈，返回增益在第 4 拍达到 0.42，随后降到 0.15。实测加回声后全曲双声道合并 RMS 提高约 0.22 dB。《Estuary · Enamel》相同对照提高约 0.32 dB。两首曲子都保留相同输入电平，回读干声补齐后加单独返回，与回读混音相差最多一个 24 位量化单位。最后 10 ms 的绝对峰值都不超过一个量化单位。尚无真人听测结论。

## 生成完整工程的 A/B 页

下列命令可以单独运行。将尾段一个 D5 的力度从 0.6408 改成 0.46，保留其余乐谱和混音。用浏览器打开最后输出的 `listen.html`。页面内嵌音频，点击播放后用 1、2、3 依次切换原版、修改版和差分。默认循环约 28 秒处的变化区间。留意调轻这个音时，后面几次回声是否也随之变化，其他乐器是否保持稳定。切换与循环不需要网络。

```sh
mkdir -p out
d=$(mktemp -d out/production-XXXXXX)
p=experiments/nixscore
s=$p/examples/estuary/production.nix
python -B "$p/workbench.py" "$s" inspect | jq '.mix | {order, automationFrames, tailFrames}'
python -B "$p/workbench.py" "$s" edit lead/home/1/curve/land --velocity 0.46 --save "$d/edit.json"
python -B "$p/workbench.py" "$s" --session "$d/edit.json" listen "$d/listen"
```

以下命令沿用上面的变量，检查独立导出和试听页是否一致。两次 `cmp` 成功时没有输出。本例 A/B 共用输出倍率 1。若某些工程在导出 A/B 时为了给差分留余量而整体衰减，比较前还需考虑这个倍率。

```sh
python -B "$p/workbench.py" "$s" render "$d/original.wav"
python -B "$p/workbench.py" "$s" --session "$d/edit.json" render "$d/edited.wav"
cmp "$d/listen/A.wav" "$d/original.wav"
cmp "$d/listen/B.wav" "$d/edited.wav"
node "$p/tests/listen.cjs" "$d/listen" lead/home/1/curve/land
python -B "$p/workbench.py" "$s" --session "$d/edit.json" cache | jq '.comparison.mix'
python -B experiments/terminal/bench_blocks.py --project "$s" --session "$d/edit.json" --block 997
```

原来的 `song.nix` 与 `production.nix` 使用不同工程 ID。复跑第 08、09 轮的编辑测量时，先对原工程另存一份会话。

```sh
p=experiments/nixscore
mkdir -p out
d=$(mktemp -d out/feedback-XXXXXX)
python -B "$p/workbench.py" "$p/examples/estuary/song.nix" edit lead/home/1/curve/land --velocity 0.46 --save "$d/edit.json"
for patch in feedback tide; do
  python -B experiments/terminal/bench_blocks.py --block 997 --session "$d/edit.json" \
    --mix "$p/examples/estuary/$patch.nix" | jq '.seek'
done
```

## 自动化对照

从项目根目录执行。前两条用本地测试数据和分轨缓存。后两条在伪终端中走正常事件循环，分别使用 SDL3 和 mpv 的空设备，不会打开真实声卡。没有本地 MIDI 素材时省略 `--assets`。

```sh
experiments/nixscore/verify.sh --assets
python -B experiments/terminal/bench_stems.py --production | jq '{medians, identicalWav}'
python -B experiments/terminal/bench_latency.py --production --backend sdl --rounds 3 | jq '{error, medianMs}'
python -B experiments/terminal/bench_latency.py --production --backend mpv --rounds 3 | jq '{error, medianMs}'
```

本机 Python 3.14.10、NumPy 2.5.5、SoundFile 0.14.0，固定种子 712、44.1 kHz、双声道。时间只作为本机记录，不用作跨机器的通过门槛。

| 《Estuary · Enamel》 | 本次结果 |
|---|---|
| 997 帧分块对照 | 1818 块，1,811,643 帧，峰值 0.23258。分块与整曲数组逐样本一致，24 位 WAV 回读通过 |
| 从尾段取 1 秒 | 首次从头预热 1660.60 ms，恢复历史后 168.34 ms。40 份历史样本共 4,070,720 字节 |
| 单音修补 | 更新 [1259394,1811643)，沿用 7 轨，重新合成 5 个音。独立 WAV 与试听页两版分别逐字节一致 |
| 终端准备 WAV 的五轮中位数 | 重新复核乐谱 84.90 ms，空缓存 1979.03 ms，改动后 101.43 ms，重播 26.78 ms。准备时间不含复核 |
| 从 A 切换到 B 后观察到进度前移 | SDL3 77.57 ms，mpv 157.07 ms，各三次取中位数。每个后端共处理 14 次播放请求 |
| 回归 | 105 项 Nix 断言、102 项工程测试、50 项终端测试、Node 试听页模拟和三份本地 MIDI 共 56,108 条消息均通过 |

[分轨测量](../../experiments/terminal/bench_stems.py)每轮将力度从 0.46 到 0.50 依次递增。五份增量 WAV 都和各自的冷启动版逐字节一致，浮点混音还分别与没有分轨缓存的 997 帧分块输出一致。对旧版《Estuary》不加 `--production` 复跑，五次增量 WAV 同样一致。

[分块测量](../../experiments/terminal/bench_blocks.py)的跳转测量使用同版保存的状态。其单音修补部分另建分块器，隔离新版校验过程中积累的状态。无缓存时需从头计算 455 个音，使用完整分轨时只需重新合成 5 个音。终端还可以从旧版安全的第 1,216,512 帧继续重建反馈状态。

独立流式模式可用 `python -B experiments/terminal/bench_blocks.py --project experiments/nixscore/examples/estuary/production.nix --output dummy` 运行。用上文的新版会话加 `--session` 实测，工程加载另计 347.63 ms，加载后 76.09 ms 预填完两块启动输出。每块 4096 帧，首播前只生成 5 个音。全曲提交 443 块，追加前观察到空队列 0 次。该数据不代表编辑器冷启动，也不能排除两次查询之间的瞬时中断。没有测真实声卡延迟。
