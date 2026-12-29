# 第九阶段 · 时间系统实验

2026-12-29。接续[实验计划](009-nixscore-plan.md)。以下命令从仓库根目录运行。使用 ChatGPT（Codex）编写的[《Sketch》](../../experiments/nixscore/examples/sketch.nix)。[时间实验版](../../experiments/nixscore/examples/timeline/sketch.nix)把中段的一个音延长到三个四分音符。原曲和普通工程接口保持原样。

## 先听两次降速

准备[手册中的运行环境](../manual.md#setup)，包括 Mido。下面的命令另用 jq 提取目录。播放前先调低音量。

```sh
p=experiments/nixscore
d=$(python -B "$p/bench_timeline.py" | jq -er .directory)
printf '%s\n' "$d"
mpv --no-config --volume=30 "$d/preview.wav"
```

两段之间静音半秒。第二小节起都是 3/4，速度从 120 降到 60 BPM。听每段后半部分，第三遍乐句的第一个音在第二段中晚半秒进入。三个四分音符的长音也晚半秒松键。拨弦会衰减，下一句的入口更容易辨认。

| 文件 | 变速点的定义 | 实际降速位置 | 长音松键 | 总长 |
| --- | --- | ---: | ---: | ---: |
| fixed.wav | 固定位置 8 | 8 | 5 秒 | 8 秒 |
| follow.wav | 第三小节开头 | 7 | 5.5 秒 | 8.5 秒 |

位置从 0 起算，单位是四分音符，记作 q。小节和拍组从 1 编号。BPM 在这里始终按四分音符计。6/8 按每分钟 80 个附点四分音符演奏时，填写 120。

## 9.1 用 Nix 查询拍号和分组

```sh
nix eval --json --file - <<'NIX'
let
  inherit (import ./experiments/nixscore/timeline.nix) meter;
  grid = meter [
    { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; }
    { bar = 2; denominator = 8; groups = [ 2 2 3 ]; }
  ];
in {
  third = grid.at { bar = 3; };
  cursor = grid.locate 8;
  last = (builtins.elemAt (grid.bars 12) 3).stop;
}
NIX
```

[拍号表](../../experiments/nixscore/meter.nix)中，`groups` 之和给出分子。这里第二小节由两个八分音符、两个八分音符、三个八分音符组成，共长 7/2 个四分音符。第三小节从 q=15/2 起。q=8 在第三小节第一组内，距组首 1/2 个四分音符。`offset` 永远使用 q 的单位。3/4 的 `[ 1 1 1 ]` 和 6/8 的 `[ 3 3 ]` 总长相同，第二组起点不同。

- `measure` 给出指定小节的起止、分组和单位。`bars` 按乐谱长度列出小节，末尾不足一小节时保留理论终点 `end` 和实际终点 `stop`。恰好到小节线时不会多出空小节。
- 换拍标记按小节号定义。`barAt` 只接纳小节线。组内偏移采用左闭右开区间，正好等于组长时须写下一组。最后一种拍号可向后推算，工程内标记仍须落在乐谱内。
- 普通音符保留引用和 q。示例另用 `lib.mapNotes` 对小节首音加重，观察 `report.follow.accents` 和 `report.original.accents`。换拍后末次重音从第三遍的 rise 移到 glint。已有的时长手调始终绑定中段 glint。为控制变量，试听不启用加重规则。

## 9.2 从拍位到秒和采样帧

[时间轴](../../experiments/nixscore/timeline.nix)的 `inspect` 接收工程标识、长度、具名拍号表和具名速度表。速度标记的 `position` 可以是 q 或小节坐标。标记必须覆盖起点，同类标记不能重合。`clock.seconds` 与 `clock.fromSeconds` 使用有理数双向换算。`frame` 对绝对位置取最近帧，恰好半帧时取偶数。`fromFrame` 返回采样点的拍位。舍入前的任意拍位可能无法从帧号恢复。

[通用时钟](../../experiments/nixscore/clock.nix)按段累计精确微秒，起音与松键分别查表，释放按秒计算。[MIDI 入口](../../experiments/nixscore/tempo.nix)仍接受整数微秒，同刻消息沿用原顺序。104 BPM 对应每四分音符 7500000/13 微秒，13 个四分音符正好 7.5 秒。导出 MIDI 时才取整为 576923 微秒。

```sh
nix eval --json --file experiments/nixscore/examples/timeline/ramps.nix slower
```

[渐变对照](../../experiments/nixscore/examples/timeline/ramps.nix)让四个四分音符内的 BPM 从 120 到 60，另有反向的 `faster`。将变化区间切成四段，取每段中点的 BPM。按 q 等分耗时约 2.765 秒，按秒等分耗时 8/3 秒。这是两种阶梯近似，尚未提供连续变速曲线。Nix 有理数受整数范围限制，未验证大量互质速度或密集曲线。

## 9.3 预览自己的修改

[命令行实验](../../experiments/nixscore/bench_timeline.py)只对上述《Sketch》时间实验版生效。把第二小节起的拍号改成 7/8，在第三小节降到 90 BPM。删去 `--render` 可只看预览，不写文件。

```sh
python -B experiments/nixscore/bench_timeline.py --draft - --render <<'JSON'
{
  "meters": { "turn": { "bar": 2, "denominator": 8, "groups": [2, 2, 3] } },
  "tempos": { "slow": { "position": { "bar": 3 }, "bpm": 90 } }
}
JSON
```

查看 `changes` 中的坐标和光标时间。光标固定在 q=8。把 `"position": { "bar": 3 }` 改成 `"position": 8`，降速点就固定在这个光标位置。输出的 `export.directory` 下有试听、会话和报告。可将生成的 session.json 路径传给 `--session` 复核，加 `--render` 重开到新目录。草稿按标记名称增改，指定 null 表示删除。非法修改返回非零状态，位置冲突在 `issues` 中列出。

```sh
nix eval --json --file experiments/nixscore/examples/timeline/preview.nix
nix eval --json --file experiments/nixscore/examples/timeline/sketch.nix report
```

[会话实验](../../experiments/nixscore/timeline-session.nix)保留每个改动标记的初始定义和新定义。重开时只复核接触过的标记。原定义改变会报告 `changed-marker`。改拍号引起的间接移动也会出现在预览里。`missing-beat` 表示原来指定的拍组已消失，修复前暂停保存和渲染。[预览案例](../../experiments/nixscore/examples/timeline/preview.nix)用前一份不可变会话模拟撤销和取消。

## 9.4 工程验证与限制

- 44.1 kHz、双声道、24 位 PCM，种子 712。原 4/4 的两种定位和换拍后的固定位置版 WAV 一致。固定位置版全部复用 12 个音。切到跟随版重算 7 个音，分轨重建区间为 [132300, 321930)。跨界长音的起音仍在第 132300 帧。
- q=8 的增益控制点从第 176400 帧移到第 198450 帧。控制点之间按采样帧线性插值。变速时保守地重算混音。缓存输出与每块 997 帧的无缓存渲染逐样本一致，降速点两侧的局部试听也与整曲切片一致。
- MIDI 为 480 PPQ。两版在 tick 1920 换拍，在 tick 3840 或 3360 降速。输出报告列出速度取整。拍组划分、标记名称和绑定关系留在工程及会话。遇到无法按 PPQ 或 MIDI 拍号表示的标记时，自定义导出保留 WAV 并在 `midi.skipped` 说明原因。
- 普通 `workbench.py` 和交互式 `studio.py` 仍使用固定 BPM。实验只提供一条全曲时间轴，保留原有 60 秒限制。小节中途换拍、弱起、局部拍号与并行乐句的速度冲突仍待讨论。未测试真实声卡播放。

[时间规则断言](../../experiments/nixscore/tests/timeline.nix)和[文件与音频测试](../../experiments/nixscore/tests/test_timeline.py)已纳入 `experiments/nixscore/verify.sh`。
