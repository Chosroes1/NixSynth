# 02 · 改完生成器，还能找到原来的音吗？

2026-12-27。接续[首轮实验](001-nixscore.md)与[本轮计划](002-nixscore-plan.md)。以下接口、名称、身份规则、保存格式和按键只用于对照实验。

本篇记录生成器与人工编辑实验。后续的选区、工程工具和声音计算见[草稿区与 DSP](002-console-dsp.md)。

## 从一次真实编辑开始

从项目根目录运行。所需工具与第一阶段相同，交互播放时另需 mpv。无需安装新包或访问网络。单独复现下列小实验无需本地参考曲。

```sh
python -B experiments/nixscore/reproduce.py out/stage2
```

这个命令要求输出目录尚不存在，避免覆盖已有作品。省略目录名时自动在 `out/` 下创建新目录并打印路径。若已经有 `out/stage2/`，直接使用其中的文件即可。

| 本地生成物 | 用途 |
| --- | --- |
| `revision/old.json` | 修改旧编排中第四个触发的力度 |
| `revision/repaired.json` | 明确选择移到 bridge 的同一实例 |
| `revision/listen.html` | 在新编排上比较修改前后和差分 |
| `estuary/listen.html` | 原创八轨作品与一次局部变奏 |
| `estuary/Estuary.mid` | 修改后的演奏信息，另含速度轨 |
| `estuary/home.json` | 单独调低最后一段主旋律中一个音的力度并改变拨弦点 |
| `cycle.wav` | Nix 直接计算一个波形周期的实验 |
| `report.json` | 冲突依据、修改字段、帧区间、导出信息及回读统计 |

两个 HTML 都是自包含的本地文件。打开后点击播放，用 1、2、3 切换 A、B 和差分。默认循环实际有差异的区域，关掉局部循环就能从头听。无需浏览器也可使用同目录的 `A.wav`、`B.wav`、`B-minus-A.wav`。

### 在终端里修复同一处编辑

```sh
python -B experiments/terminal/studio.py \
  --project experiments/nixscore/examples/revision/new.nix \
  --session out/stage2/revision/old.json
```

1. 查看 Review 面板。原地址 `keys/intro/c/pulses/hit-4` 仍然存在，但它的实例标识由 `first` 变成了 `replacement`。旧修改没有应用到这个音上。
2. 输入 `:candidate 1 1` 并按 Enter。光标移动到 `keys/bridge/c/pulses/hit-4`。这一步只选中候选。
3. 输入 `:retarget 1` 并按 Enter。现在第四次触发的力度由 0.8 降到 0.35。按 `u` 能回到待处理状态，`r` 重做。也可用 `:drop 1` 彻底移除修改。
4. 按空格试听，`:w` 另存到 `out/sessions/`，`:q` 退出。新文件配合相同的 `--project` 和 `--session` 重开。

这个例子同时改变了网格和父乐段。[旧版](../../experiments/nixscore/examples/revision/old.nix)每四拍分 16 格、触发 5 次。[新版](../../experiments/nixscore/examples/revision/new.nix)分 32 格、触发 7 次。两者通过[同一个函数](../../experiments/nixscore/examples/revision/phrase.nix)生成，显式按触发次序标识音符。新位置在乐句内第 13/8 拍，乐句起点是第 4 拍，所以绝对起点是 45/8 拍。标识只能作为证据，不能单凭候选唯一就自动决定音乐意图。

## 三种写谱方式与两种编辑意图

[compose.nix](../../experiments/nixscore/compose.nix) 在原有的 [score.nix](../../experiments/nixscore/score.nix) 上加入了一组可选函数。现有的 `pattern`、`sequence`、`par`、变换和有理数时间仍然可用。

```sh
nix eval --json --file experiments/nixscore/examples/spelling.nix
nix eval --json --file experiments/nixscore/tests/composition.nix
```

[同一乐句的三种拼写](../../experiments/nixscore/examples/spelling.nix) 都演奏第 0、1 拍的 A4，时值均为 1/4 拍，力度均为 0.7，片段总长两拍。

| 写法 | 适合的操作 | 修改时要留心 |
| --- | --- | --- |
| 事件属性集 | 直接写绝对拍位、重叠和复音 | 插入一个音后，其余拍位不会自动后移 |
| `line`、`note`、`rest`、`chord` | 顺序录入旋律，休止和和弦直接占据时间 | 改变一步的跨度会移动后面的音。用 gate 单独改变松键时间 |
| `rhythm`、`pulses` | 写节奏字符串或参数化生成器 | 需要明确按格号、触发次序还是拍位匹配 |

前两种结果包含相同的身份。第三种用 `slot-0`、`slot-2` 表示格号。声音事件相等无法推出编辑意图相等。`rhythm` 中 `X`、`x`、`o` 分别表示强、普通、轻触发，点表示空格。音名以 A4 为 69，升号写作 Cs4 等合法 Nix 标识符。

[短例 sketch.nix](../../experiments/nixscore/examples/sketch.nix) 展示混合写法。下面的四拍片段包含两个同时发声的具名事件。末音只按住半拍，整个步骤占两拍。

```nix
{ lib }:
let
  inherit (lib) note chord line rest eighth quarter half;
  inherit (lib.pitches) D4 F4 A4 E5;
in lib.project {
  id = "first";
  title = "First";
  bpm = 96;
  tracks.bells.score = lib.occurrence "opening" (line "water" [
    (note "rise" D4 eighth)
    (rest eighth)
    (chord { left = F4; right = A4; } quarter)
    ((note "glint" E5 half) // { gate = eighth; velocity = 0.52; })
  ]);
}
```

顺序构造时最初惰性累计时间和重复拼接列表，在 1,500 个音符时出现求值栈溢出。改用按索引共享前一终点、从左向右强制计算游标、一次合并事件。12,000 个三分之一拍事件得到精确的 4,000 拍。测试只取长度与数量，不能据此推断交互导出的速度。

### 修改跟随哪个事件

`occurrence` 提供作者维护的实例标记。候选查找同时要求该标记、原型名和事件名匹配。移动时保留标记，复制为独立演奏时换标记。任意 Nix 函数的作者意图无法从扁平结果自动还原。

| 规则 | 16 格 5 次时选中的音 | 32 格 7 次后生效的音 |
| --- | --- | --- |
| ordinal | 第 4 次 | 第 4 次，13/8 拍 |
| slot | 格号 9 | 第 3 次，9/8 拍 |
| beat | 9/4 拍 | 第 5 次，9/4 拍 |

- `follow` 按生成器声明的规则跟随。没有 occurrence 或明确身份规则时，继承值变化会产生 `needs-review`。仅凭相同路径和相同值无法检测完全相同的替换。
- `exact` 同时要求路径和完整继承值一致。移调、参数变化、提前或延后都可能引发 `changed-snapshot`。它适合作为保守的对照方案。复制标记造成多个候选时，可以明确选择一个地址并用 exact 固定。
- `moved`、`reused-path`、`ambiguous-occurrence`、`missing-target` 分别表示移动、原地址被复用、实例标记歧义、目标消失。候选的存在不会自动修改会话。
- 在相同实例上，原来合法的相对移调也可能越过音高范围。这时标为 `unplayable-edit`，保留可查看的继承值。冲突阻止播放、普通编辑及声音和 MIDI 导出。检查、修复、放弃和另存仍可用。
- 多个声部共用拍位时应再提供不同事件名或不同声部路径。同一个网格生成器里的重复事件名会在生成属性集之前被拒绝。

### 修改跟随哪个数值

绝对音高和相对音程可以独立于目标匹配方式选择。按 `i` 后用 `p` 切换。原型 69 升到 70 后再把原型改为 72，Pitch Δ 得到 73，Pitch = 保持 70。当前以相对音程作为普通升降调的实验默认值。相对移位以绝对拍轴的有理数增量记录。

## 工程加载与命令行

普通 Nix 属性集可以直接返回 `{ title, bpm, score, ... }`。函数入口接受 `{ lib }`，可以任意 import、变换和组合。工程应声明稳定的 `id`，省略时退回到本机绝对路径，移动文件后加载器会因工程 ID 改变而拒绝旧会话。只加载可信源码。会话是数据，不能指定要执行的 Nix 路径。

[open.nix](../../experiments/nixscore/open.nix) 载入工程。[project.py](../../experiments/nixscore/project.py) 保留本次求值快照。改变的编辑交由 [review.nix](../../experiments/nixscore/review.nix) 比较证据，通过后才交给第一阶段的 [edits.nix](../../experiments/nixscore/edits.nix)。终端内 `:reload` 明确重读源码，成功后停止播放并重置旧谱的撤销栈。读取失败或工程 ID 改变时保留原视图。

```sh
p=experiments/nixscore
old=$p/examples/revision/old.nix
new=$p/examples/revision/new.nix
work=$(mktemp -d)
python -B "$p/workbench.py" "$old" inspect
python -B "$p/workbench.py" "$old" edit keys/intro/c/pulses/hit-4 --velocity 0.35 --save "$work/old.json"
# 预期退出码 1。此时查看 basis、direct、candidates 和 rule
python -B "$p/workbench.py" "$new" --session "$work/old.json" review
python -B "$p/workbench.py" "$new" --session "$work/old.json" retarget keys/intro/c/pulses/hit-4 keys/bridge/c/pulses/hit-4 --save "$work/fixed.json"
python -B "$p/workbench.py" "$new" --session "$work/fixed.json" diff
python -B "$p/workbench.py" "$new" --session "$work/fixed.json" listen "$work/listen"
```

| 子命令 | 用途 |
| --- | --- |
| inspect、trace、check | 查看工程和可复制的地址，追溯继承值和变换，验证结果 |
| review、diff | 比较旧选择与新目标，查看实际修改的字段 |
| edit | 调整指定字段，保留未指定字段。支持 `--pitch` 或 `--transpose`、`--velocity`、`--pick`、`--shift`、`--mute`、`--no-mute`、`--mode` |
| retarget、drop | 改指或移除会话中的修改。目标已有修改时拒绝覆盖。原地址同时作为新地址可表示接受新值 |
| scratch | 在选区上查询或预览 Nix 变换。指定 `--save` 才把有变化的候选编辑层写到新文件 |
| render、midi | 导出单个 WAV 或演奏 MIDI，未做音色映射 |
| compare、listen | 在同一新编排上导出 A/B 和差分 WAV，listen 另生成自包含 HTML。两版完全相同时无需差分，用 render |

标准输出为 JSON，诊断走标准错误。退出码 0 正常，1 存在待复核问题，2 输入或运行失败。多处冲突可逐条修复，保存成功仍有剩余冲突时返回 1。`edit`、`retarget`、`drop` 要求 `--save` 指向新文件。地址分段编码，例如事件名中的斜杠在命令行写为 `%2F`。会话内部保留结构化引用。

## 乐器、编曲与声音验证

[《Estuary》](../../experiments/nixscore/examples/estuary/song.nix) 有四段，每段四小节，104 BPM。和声进行与[声部函数](../../experiments/nixscore/examples/estuary/voices.nix) 分开。旋律的 curve 原型在开头、第二段和结尾复现，玻璃般的短拨弦由和弦生成，底鼓和边击在第二段加入。最后一次 curve 的 land 做了局部变奏。此处同时改了力度和拨弦位置，不能把听到的所有差异归因于单一参数。

| 声部 | bass | glass | hat | kick | lead | pad | reply | rim |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 音符数 | 46 | 108 | 80 | 36 | 76 | 64 | 12 | 33 |

`instrument` 让 Nix 在轨道上声明算法和默认参数，单音参数可以继续覆盖。pluck 和 reed 用有限泛音与起音噪声，kick 用下滑相位，snare 和 hat 结合噪声与振荡。attack、decay、release 单位为秒。沿用 pick 这个字段做打击声瞬态控制是临时折衷。噪声种子为 712，与结构化事件引用共同决定每个音的随机序列。

[cycle.nix](../../experiments/nixscore/examples/cycle.nix) 进一步把一个周期的数值生成交给 Nix 函数。它在 64 个相位取样并生成不对称三角波。执行引擎读取复数傅里叶系数，去掉直流和超过奈奎斯特频率的分量，按指定音高合成。测试检查 A3 的主峰在 220 Hz 附近，二次谐波与基频振幅比大于 0.1。没有让 Nix 为整曲逐帧求值。

两组差分均以新版谱作为基线。44,100 Hz，双声道，24 位 PCM，固定随机种子，每组内共用增益。表中非零范围含首尾，帧号从 0 开始。

| 实测 | 路径修复 | Estuary |
| --- | ---: | ---: |
| 复用音符 / 总音符 | 20 / 21 | 454 / 455 |
| 帧数 | 294,000 | 1,658,991 |
| 目标起音、松键、尾部终点 | 137812、139344、152574 | 1259394、1295968、1317136 |
| 差分非零范围 | 137813–152572 | 1259395–1317134 |
| 修改 | 力度 0.8 → 0.35 | 力度 0.6408 → 0.46，拨弦 0.19 → 0.31 |

回读检查确认 B − A 与差分在一个 24 位量化单位以内，差分位于目标音的起音至尾部之间。Estuary 长约 37.62 秒，峰值约 0.85。独立完整渲染与复用版都已对照。导出的 MIDI 为格式 1，480 PPQ，8 条声部轨加速度轨，回读 455 个音。算法、参数、实例和编辑关系不会出现在演奏 MIDI 中。

## 复跑记录

2026-12-27 在项目根目录运行 `experiments/nixscore/verify.sh --assets`，通过 75 + 27 项 Nix 断言、41 + 13 项 Python 测试和 Node 试听页模拟检查。三份用户提供的 MIDI 共 48 轨、56,108 条消息，逐条解码回读及采样帧核查通过。未修改原始素材。

另用伪终端操作旧会话，验证拒绝播放、选择候选、重新绑定、阻止未保存退出、撤销、重做、空音频输出播放和终端设置恢复。用 `reproduce.py` 重新生成演示后，与分步命令行产生的两份试听页、WAV 和 MIDI 逐字节一致。会话解码后相等，对象成员的书写顺序可以不同。

## 限制与下一次讨论

- 通用入口目前接受固定正整数 BPM、可被离线实验验证的音符及参数。音频时长上限 60 秒。导出 MIDI 暂限 16 轨、4/4 和能精确表示的 tick，乐器与鼓组未做 GM 分配。不要用它推断真实音色。
- 终端要求整数音高、正长度和片段内的起点。空谱可以在命令行检查和清理旧编辑。通用入口与两套旧预设分别保留带证据会话和原来的裸编辑数组。旧文件没有历史选择依据，不能自动补齐。
- 显式标识由作者维护。同一标识和同一引用同时分配给了不同的逻辑实例时，即使所有可见值相同也无法区分。复杂生成器应自行描述身份。是否一律要求稳定标识，是否保留两种绑定方式，仍需创作者决定。
- Nix daemon 套接字在沙箱中不可访问。纯 Nix 求值、当前 Python 工具和文件回读已验证，尚未验证 derivation 缓存或可复现开发环境。没有安装新依赖。真实设备音频和跨平台交互仍需人工体验。
