# 07 · 用 Nix 接一条共享回声

接续[分块渲染](006-block-rendering.md)。这次试的是一件具体的事。让主旋律和应答共同进入一个有轻微饱和的延迟，鼓和低音保持清楚。改动主旋律时，既要更新原声，也要更新这两个声部共同产生的回声。

## 接线与对听

[乐谱](../../experiments/nixscore/examples/estuary/song.nix)仍负责安排 8 条轨道和各自的乐器。[混音文件](../../experiments/nixscore/examples/estuary/mix.nix)接收工程的轨名、速度、采样率和几个 Nix 函数，返回命名节点与输出端。文件由独立实验命令显式传入，只使用可信的本地 Nix 文件。原工程、编辑会话和终端播放方式不变。

```text
kick + rim + hat → drums ──┐
bass + glass + pad ────────┼→ dry ──────────────────┐
lead + reply → melody ─────┘                        ├→ master
                └─────→ send → colour → return ─────┘
```

`dry` 把旋律、鼓组、低音、玻璃音色和铺底汇入同一条总线，按 Nix 列表指定的顺序相加。这里的干声已包含乐器内部的处理。延迟取八分音符，按每拍一个四分音符计算，104 BPM 和 44.1 kHz 下取整为 12,721 帧，约 288 毫秒。主旋律与应答先相加，再延迟、饱和并以 0.25 倍返回。饱和是非线性的，重叠时将两个声部分别处理再相加会得到不同的结果。

[干声版本](../../experiments/nixscore/examples/estuary/dry.nix)用 Nix 的 `//` 保留所有节点，只覆盖 `output` 为 `"dry"`。程序跳过整条效果支路。也可以将混音文件中的 `colour = drive 1.5 "send";` 换成 `colour = gain 1.0 "send";`，让延迟声原样进入返回增益。

从项目根目录运行以下命令做离线检查，无需音频设备。

```sh
p=experiments/nixscore/examples/estuary
python -B experiments/terminal/bench_blocks.py --mix "$p/mix.nix" --block 997
python -B experiments/terminal/bench_blocks.py --mix "$p/dry.nix" | jq '.mix'
```

如需用 SDL3 试听，先调低音量，再依次运行。留意高音收住后半拍的空隙，第二遍会有较弱的重复。底鼓和低音没有进入发送。两遍使用相同的轨道输入增益 0.25，加入回声后，全曲双声道合并 RMS 约高 0.32 dB。听感仍需人判断。

```sh
p=experiments/nixscore/examples/estuary
python -B experiments/terminal/bench_blocks.py --mix "$p/dry.nix" --output play
python -B experiments/terminal/bench_blocks.py --mix "$p/mix.nix" --output play
```

## 分块执行与跳转

[求值入口](../../experiments/nixscore/mix.nix)把轨道引用编码为带 `@` 的名字。其余字符串引用混音节点。[执行器](../../experiments/nixscore/mixgraph.py)从输出追溯输入，按依赖次序安排计算。每个节点在一块中只计算一次，多个下游共用结果。JSON 中 `mix.order` 列出执行次序，`mix.nodes` 给出实际接线与参数，`mix.unused` 列出未接入输出的节点。未接入的节点仍要通过检查，防止切回去才遇到断线或环路。

| Nix 写法 | 对双声道信号的操作 |
| --- | --- |
| `sum [ a b ]` | 按列表顺序逐个相加 |
| `gain k a` | 乘以线性增益 k |
| `drive k a` | 先算 x = k × a，再输出 x / (1 + abs(x)) |
| `delay d a` | 只输出 d 帧前的输入，开头补零 |

[分块渲染器](../../experiments/nixscore/blocks.py)只合成通往输出的轨道。每次播放或跳转都新建延迟缓冲，同一遍内各块连续使用。串联延迟相加，分支取最长路径。跳转时提前这么多帧重建历史，末尾同样补足余量。保留原乐谱和乐器的完整时间范围，所以末尾可以有静音。整曲参照用完整分轨和数组平移计算延迟。两条路径共用求和、增益和饱和逻辑，另用[独立测试](../../experiments/nixscore/tests/test_mixgraph.py)核对脉冲位置、左右声道、饱和计算与分支顺序。

本次 SDL3 空设备测量使用 4096 帧一块。加载和求值 145.78 ms，加载后 71.65 ms 预填完两块并启动输出，只合成了 455 个音中的 5 个。全曲提交 409 块，共 1,671,712 帧，追加前观察到空队列 0 次。复跑时把 `--output play` 换成 `--output dummy`。尚未测真实设备和听感。

## 改动一个音

```sh
mkdir -p out
d=$(mktemp -d out/mix-XXXXXX)
p=experiments/nixscore
python -B "$p/workbench.py" "$p/examples/estuary/song.nix" edit lead/home/1/curve/land --velocity 0.46 --save "$d/edit.json"
python -B experiments/terminal/bench_blocks.py --mix "$p/examples/estuary/mix.nix" --block 997 --session "$d/edit.json" | jq '.patch'
```

原声影响区间为 `[1259394, 1317136)`。沿每条连接传播，延迟将区间平移，求和取并集。回声和原声有重叠，合并成 `[1259394, 1329857)`，共 70,463 帧，占新版的 4.22%。如果改的是鼓，影响只沿干声支路传播。更改有效接线、节点参数或输入增益时保守地重算全部输出。

两种修补方法都与新版整曲逐样本相等。下表是本机单次运行，计时含确定区间和复制旧混音，排除原版准备、工程加载和结果校验。

| 修补方法 | 合成音数 | 耗时 |
| --- | ---: | ---: |
| 临时分块重建含预热的全部相关声部 | 40 | 188.22 ms |
| 保留上次完整分轨，更新主旋律并从缓存切片重建混音 | 5 | 56.48 ms |

后者沿用[已有分轨缓存](003-incremental-preview.md)，复用另外 7 轨。仍需保留完整分轨并重新计算窗口内的总线。首次按需播放不会自动准备这个缓存。两种方法目前在[实验命令](../../experiments/terminal/bench_blocks.py)内对照，尚未接到编辑器。

本轮执行 `experiments/nixscore/verify.sh --assets` 通过 102 项 Nix 断言、90 项工程测试、47 项终端测试、Node 试听页模拟及三份 MIDI 共 56,108 条消息核查。另以 SDL3 空设备跑完混音，离线分别回读干声、混音和单独返回的 24 位 WAV，量化前干声补齐后加返回与混音逐样本相同。

当前实验最多 64 个处理节点，单条路径累计延迟不超过 4 秒，拒绝反馈环路。这些限制只用于这次有限长度的历史重建。下一步值得比较在总线上加入有反馈的延迟后，从头预热与从保存的状态恢复各要花多少时间和内存。
