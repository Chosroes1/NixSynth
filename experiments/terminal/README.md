# NixSynth 终端交互实验

在项目根目录运行。沿用 Nix、Python、NumPy、SoundFile，默认在播放时调用 mpv。启动时无声，开始播放前请先调低音量。可加 `--silent` 使用空音频输出。

Linux 上可以用 `--backend sdl` 试验[常驻 SDL3 输出](../../docs/experiments/005-resident-output.md)，需要本机已有 `libSDL3.so.0`。按键和工程文件保持不变。首次播放打开设备，之后直接提交浮点混音，暂停和切换时清空输入队列，重载或退出时关闭。搭配 `--silent` 只使用 dummy 驱动。可用 `:cache` 检查音频流是新建还是复用。

```sh
python -B experiments/terminal/studio.py --wide
python -B experiments/terminal/studio.py
```

第一条打开四轨、64 拍的测试编排，第二条打开首轮的两声部《Lanterns》。[wide.nix](wide.nix) 将原曲的两个声部分别叠加较轻的高、低八度，重复四轮，共 288 个音。这里按已知片段路径区分轨道，轨道命名和工程格式仍待讨论。

## 打开独立工程

有内置 `mix` 的工程会把试听信号送入[工程混音图](../../docs/experiments/011-project-mix.md)。试试 [Porcelain](../nixscore/examples/porcelain.nix) 或[《Estuary · Enamel》](../nixscore/examples/estuary/production.nix)。在 `:cache` 中，`Bus` 显示本轮重建的输出帧数与总帧数，`tail` 是额外的效果尾音帧数。经过乐谱末拍后 `Tail +` 显示已过的拍数。A/B 片段共用 0.25 的轨道输入增益和相同的尾音余量。更改 Nix 中的效果与接线后用 `:reload` 重新求值。

```sh
python -B experiments/terminal/studio.py --project experiments/nixscore/examples/estuary/song.nix
```

`--project` 可打开可信的本地 Nix 表达式。轨道名从求值结果中读取。这个入口保存带选择依据的会话，配合同一个工程 ID 和 `--session` 恢复。命令行也可用 [workbench.py](../nixscore/workbench.py) 读写。原有两个预设继续使用编辑数组。

- `:edit follow` 沿用生成器规则，`:edit exact` 要求当前路径和整个继承值保持一致。普通 `i` 保留已有绑定方式，新修改暂用 follow。
- 编辑时按 `p` 在绝对音高和相对移调间切换。Pitch = 表示固定音高，Pitch Δ 表示相对继承音高的半音变化。它们与目标绑定方式独立。
- 在外部改谱后执行 `:reload`。成功时保留当前编辑层，清除旧谱的撤销栈并停止播放。求值失败或工程 ID 改变时保留原视图。
- `:review N` 检查第 N 条修改。Old、Now 分别表示旧选择和目前占用原地址的音符。箭头标出候选，序号从 1 开始。Esc 收起面板。
- `:candidate N K` 选中第 K 个候选。也可以直接浏览到期望目标。`:retarget N` 才会把第 N 条修改绑定到选中音。`:retarget N exact` 可显式选择重名实例中的一个并固定其快照。`:drop N` 删除该修改。两者均能用 `u` 撤销。
- 未解决的修改保存在会话里，不给替代者生效。存在冲突时暂停试听和普通编辑。若删光了所有音符，没有可选目标，可在命令行使用 `review` 和 `drop`。

详见[重新生成与修复示例](../../docs/experiments/002-nixscore.md)。只有旧模式按声部固定路由，通用入口没有固定四轨限制。

## 选区和 Nix 草稿

以下命令适用于 `--project`。可以先用 [Sketch](../nixscore/examples/sketch.nix) 或 [Prism](../nixscore/examples/prism.nix)。

| 操作 | 按键 |
| --- | --- |
| 标记或取消标记当前音 | `m`，没有标记时默认使用光标音 |
| 替换选区 | `:select track`、`:select siblings`、`:select all`、`:select clear` |
| [多音预览](../../docs/manual/batch.md) | `:batch invert up chord`、`:batch transpose 2 family`、`:batch shift 1/3 range 0 2`。省略范围时使用标记 |
| 复核和撤销 | `:batch` 查看固定成员、生成变化和冲突。`:unbatch` 移除整组，保留原有手调 |
| 打开草稿 | `:nix`，方向键移动，Enter 换行，Ctrl-L 清空，Esc 收起，退出程序后丢弃 |
| 运行草稿 | Ctrl-G，试试 `map (n: n.pitch) selection` 或 `apply (n: { pitch = n.pitch + 2; })` |
| 查看或执行工程工具 | `:tools`、`:tool soften`。Prism 也可用 `:tool fold` |
| 固定选区并随谱重算力度 | `:rule soften`，可加 `exact` 或 `follow`。预览后按 Enter 提交 |
| 跟踪本轨同源音 | `:rule soften family` 从光标音建立条件，可加 `exact` 或 `follow`。忽略已有标记 |
| 复核动态成员 | `:members` 查看差异，`:refresh soften` 预览新增成员，Enter 接受，Esc 取消 |
| 固定已有成员 | `:freeze soften` 停止查询新成员，已接受的成员继续重算力度，按 `u` 撤销 |
| 查看当前音的力度计算 | `:why` 展示继承、规则、手调和最终力度 |
| 切换计算顺序 | `:order soften manual-first` 先手调，`:order soften rule-first` 先执行规则 |
| 旁通与恢复 | `:bypass soften` 暂停整组规则，`:enable soften` 恢复。预览后按 Enter 生效 |
| 检查或解除规则 | `:rules` 查看成员与力度，`:unrule soften` 解除整组，保留手工修改，按 `u` 撤销 |
| 滚动输出 | PgUp、PgDn 或滚轮 |
| 试听预览 | 小写 `a` 当前、`b` 候选，空格暂停或播放候选 |
| 提交或放弃预览 | Enter 记为一次编辑，Esc 放弃。回到普通模式可用 `u`、`r` |
| 定位 | `:source` 查看定义附近，`:line 9` 反选该行的演奏，`:editor` 编辑定义，`:editor entry` 编辑工程入口，返回后 `:reload` |

支持终端括号粘贴。粘贴只向已打开的草稿插入文本。草稿限制 16,384 字符，查询面板最多显示 65,536 字符。请只执行可信输入。详见[选区、Nix 草稿和声音计算](../../docs/experiments/002-console-dsp.md)。

在 [3.1 的示例](../../docs/experiments/003-velocity-rules.md)中，`:tool soften` 用当前力度计算一次并保存逐音结果。`:rule soften` 在工程加载时用生成器的力度重算。手调力度优先，在编辑模式选中 Velocity 按 Backspace 恢复规则值。`:drop N` 会移除该成员的整条修改，包含它的手工例外。

在 [3.2 的示例](../../docs/experiments/003-family-selection.md)中，重载会重新查找同轨、同原型、同事件名的音。新成员要显式接受才参与规则。原来的 `:select siblings` 仍按原型与事件名跨轨选择一次。

在 [3.3 的示例](../../docs/experiments/003-rule-order.md)中，先手调再执行规则时，Vel in 和草稿的 `n.velocity` 都是送给规则的力度，Vel out 和 `n.effectiveVelocity` 是发声时的力度。Backspace 移除手工值，保留规则。

## 建议先试的一组操作

1. 打开四轨版本，按 `4` 看全曲。每轨的小图显示每列最大力度。↑ ↓ 切轨时会保持最初选中的拍位，选择该轨离它最近的音。
2. 按空格播放，输入 `:solo low` 再按 Enter。再次输入同一条命令解除独听。点击轨道表的 Mute 和 Solo 列也能切换。按 `0` 停止并回到开头。
3. 按 `1` 打开卷帘，滚轮缩放，拖动网格空处平移。点击一个音，再按 `i` 拖动选中的菱形，松开后预览。按 Esc 取消这组修改。再试一次，按 Enter 提交，`u` 撤销。
4. 按 `3` 查看同源实例，试试 `[` 和 `]`。切换到 `2` 查看精确拍位。
5. 调整终端窗口大小，在双栏时拖动中间的 ⋮ 分隔线。按 `?` 看按键。输入 `:q` 再按 Enter 退出。

## 编辑与保存

| 操作 | 按键 |
| --- | --- |
| 普通模式选音、切轨 | ← → 在当前轨选音，↑ ↓ 切轨 |
| 按来源移动 | `[`、`]` 在同原型同事件的实例间移动 |
| 进入编辑 | `i` 或 `:edit`，暂停播放并保留原值 |
| 选择参数 | Tab 或点击参数名 |
| 调值 | 编辑时 ↑ ↓ 调整相对音高、拨弦点或力度，退格恢复当前字段的继承 |
| 微分音与逐音曲线 | 普通工程按 `V` 放大到音分网格。编辑时按 `t` 输入 `cents=25 glide=50 vib=5,12` 后按 Enter 应用到草稿。用 `a`、`b` 对听，详见[逐音编辑](../../docs/manual/pitch.md) |
| 移动音符 | 编辑时 ← → 每步 1/12 拍，拖动选中音可同时改变起点与音高 |
| 切换保持时长或谱面终点 | 普通工程编辑时按 `k`。切换只影响后续移动。`KEEP OFF` 和 `KEEP SCORE OFF` 都锁定起音加谱面时长。启用[按键比例或连奏](../../docs/manual/expression.md)时，实际松键仍可能移动 |
| 手调谱面时长 | `g` 后输入正整数或分数，例如 `1/4`，Enter 预览，Esc 退出输入。大写 `G` 移除手调时长和设时长步骤，将锁定谱面终点的步骤改成平移，保留起音移动 |
| 保留步骤 | 大写 `S` 提交。重开时在当前原谱和已有手调值上依次重算。会话使用实验标识 `nixscore-gesture-study-1`，同时含逐音音高修改时用 `nixscore-pitch-study-1` |
| 固定结果 | 大写 `F` 合并当前音的时间步骤。平移保留相对偏移，锁定谱面终点的结果保存为固定时长 |
| 查看与修复 | `:gestures` 列出当前音的步骤。也可先 `:review N` 再 `:gestures` 检查第 N 条修改。`:dropstep N K` 只移除其第 K 步，编号从 1 开始，可撤销 |
| 局部试听 | `a` 听进入编辑时的版本，`b` 听当前草稿，空格暂停或从片段开头听草稿 |
| 提交与取消 | Enter 将这一组修改记为一次操作。第一次锁定谱面终点移动后提示选择 `S` 或 `F`。已有步骤时 Enter 继续保留步骤。Esc 取消整组。都恢复编辑前的播放位置 |
| 撤销与重做 | 普通模式 `u`、`r` 或 `:undo`、`:redo` |
| 保存 | `:w` 或 Ctrl-S，另存为 `out/sessions/` 中带时间戳的新 JSON |
| 退出 | `:q` 或 Ctrl-Q，存在未保存修改时阻止退出 |
| 保存并退出、放弃并退出 | `:wq`、`:q!` |

冒号命令都按 Enter 执行。单按 q 或 Ctrl-C 不会退出。普通模式点击弦线也不会改谱。编辑模式只预览当前目标，先提交或取消才能换目标、保存、播放整曲或退出。星号表示编辑层与上次保存不同。关闭整个终端或强制结束进程仍会丢失未保存的操作。

原型 Nix、试听状态、撤销历史和布局都不写入。旧模式用同一版本重开，例如 `python -B experiments/terminal/studio.py --wide --session out/sessions/文件名.json`。两轨版本省略 `--wide`，其编辑层也可交给首轮的 lab.py。旧模式的失效引用会报错。重定位实验仅在 `--project` 入口开启。普通工程可在卷帘中显示微分音和逐音曲线。

## 时间轴与视图

`--project` 支持[全曲时间轴](../../docs/manual/timeline.md)。卷帘按四分音符等距排列，启用时间轴时显示小节、拍组与速度。命令按 Enter 执行。

| 操作 | 命令 |
| --- | --- |
| 选择时间标记 | 点击 BAR 行的蓝色拍号或 BPM 行的速度，或在 `:timeline` 中按 ↑ ↓，Enter 定位 |
| 移动标记 | 鼠标拖动或列表中按 ← →，按小节绑定的拍号每步一小节，固定 q 的拍号与速度每步 1/12 个四分音符，弱起固定在开头 |
| 渐快与渐慢 | 先放终点，再用 `:tempo 120 at bar 2 ramp q` 让 BPM 按拍变化，换成 `ramp seconds` 则按秒变化。`ramp step` 取消渐变。列表中选中速度标记按 `c` 切换，顶栏显示瞬时 BPM |
| 调整速度或绑定 | 列表中选中速度标记，`+`、`-` 调 BPM，`f` 固定 q，`g` 跟随拍组 |
| 拍组内变速与定位 | `:tempo 90 at bar 3 beat 2 offset 1/2 as slow`、`:seek bar 3 beat 2 offset 1/2` |
| 修复标记 | REPAIR 中 ↑ ↓ 切换冲突，← → 选择，Enter 预览，Esc 取消。详见[修复选项](../../docs/manual/timeline.md#修复标记冲突) |
| 定位 | `:seek 17/2`、`:seek bar 3`、`:seek sec 4.5` |
| 调整起始速度或增加变速点 | `:tempo 110`、`:tempo 90 at bar 3` |
| 固定具名变速点的位置 | `:tempo 90 at q 8 as slow` |
| 试改拍号或分组 | `:meter 3/4 at bar 2`、`:meter 7/8 2+2+3 at bar 2` |
| 删除标记 | `:meter drop NAME`、`:tempo drop NAME` |

草稿面板列出直接和间接移动的标记、光标秒数、乐谱时长和音符地址。`a`、`b` 从同一拍位重听局部，Enter 提交，Esc 取消。`u`、`r` 撤销和重做，`:w` 另存时间标记与单音编辑。

- `1` 卷帘、`2` 事件表、`3` 来源树、`4` 轨道。切换视图保留选中的音。金色代表当前音，薄荷绿标记同源音。音符堆叠时优先绘制选中音，密集处可在事件表精确选择。
- 滚轮围绕指针缩放时间，`+`、`-` 围绕视口中心缩放。`v`、`V` 每行显示更多、更少半音。卷帘标题给出当前轨、起点、可见拍数和每行半音数。纵向压缩时，行标签是该行代表音高。精确值见参数栏或事件表。
- 拖动空白网格可水平和垂直平移。`,` 和 `.` 前后移动半屏。手动平移或滚轮缩放暂停播放跟随，按 `f` 切换。拖动音符按位移取整到 1/12 拍。字符格精度有限，放大可提高定位精度。
- 最小 48 列 × 16 行。达到 80 列 × 24 行时显示右侧参数和单音起音波形，蓝色表示继承值，金色表示生效值。两条曲线共用幅度标尺。拖动分隔线或按 `<`、`>` 改变比例，到最小面板宽度时停止。缩为单栏后参数移到底部，放大恢复比例。
- 适配依据为终端行列和鼠标事件。Linux 下无需调用 Hyprland、niri 或桌面环境接口。[terminal_io.py](terminal_io.py) 使用 POSIX 终端模式、ANSI、SGR 鼠标事件，关闭程序时恢复原终端。Windows 原生终端输入、Nix 执行和音频进程仍需单独验证。

## 试听边界

空格播放或暂停，`0` 停止，`L` 切换整曲循环，点击刻度定位。对应命令有 `:play`、`:pause`、`:stop`、`:loop`、`:seek 17/2`。`:mute` 与 `:solo` 默认作用于当前轨，也可带轨名。允许多轨独听，静音优先。它们只改变试听混音。

手工编辑和规则预览都支持[局部对听](../../docs/experiments/004-local-audition.md)。从两版最早变化前四分之一拍开始，覆盖较晚结束的尾音。按 `a`、`b` 从共同起点重听。继续调整音符会停止当前试听。在普通模式提前按 `L` 开启循环，进入编辑后循环的是试听片段。退出预览后输入 `:cache` 可查看 `Clip` 的绝对起止帧。

[分轨缓存](../nixscore/stems.py)保留未缩放音频。改谱后沿用未变化的轨道，变化轨道只重建受影响的时间段。预览 A/B 时两版使用公共增益。退出预览或在普通播放后输入 `:cache` 查看主循环最近一次接收的准备耗时、缓存占用、复用轨道、重算原因和采样帧区间。取消的后台任务仍可能完成计算，但不会覆盖这里的报告。[3.4 实验记录](../../docs/experiments/003-incremental-preview.md)有完整复跑步骤。

用 `python -B experiments/terminal/bench_latency.py --rounds 1` 测一次按键、重播和 A/B 切换。输出为 JSON，字段说明和对照方法见[位置反馈和连续切换](../../docs/experiments/004-terminal-latency.md)。

[transport.py](transport.py) 负责后台准备。mpv 读取试听 WAV，SDL3 接收内存中的采样。切换监听、定位或恢复时从指定位置重启预览，可能有短暂间隔。播放线取自 mpv 的进度报告或 SDL3 已消耗的输入帧。循环包含尾音，未做无缝循环或采样级同步。测试用空音频输出，不验证声卡延迟。

```sh
python -B experiments/terminal/studio.py --wide --preview Tracks
python -B -m unittest discover -s experiments/terminal -v
```
