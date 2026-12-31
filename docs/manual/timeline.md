# 全曲时间轴

用时间轴定义拍号、拍组和分段速度。卷帘按音乐时间等距显示，播放光标经过降速点后移动得更慢。仅换拍号时，普通音符的拍位与时值保持不变。跟随小节的变速点会移动，读取拍组的生成函数也会重新求值。

## 在 Nix 中定义

在 `lib.project` 的参数中使用 `bpm = 104;` 可以保持全曲 4/4 和固定速度。要声明时间标记，用以下字段替换 `bpm`。示例要求乐谱覆盖第三小节开头。

```nix
timeline = {
  meters.start = { bar = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
  meters.turn = { bar = 2; denominator = 8; groups = [ 2 2 3 ]; };
  tempos.start = { position = 0; bpm = 120; };
  tempos.slow = { position.bar = 3; bpm = 90; };
};
```

- 普通小节与拍组从 1 开始。位置 q 从 0 开始，以四分音符为单位。BPM 始终按四分音符计。6/8 拍每分钟 80 个附点四分音符应填 120。
- 拍号的分子等于 `groups` 之和。第二小节为 7/8，分为 2、2、3 个八分音符，第三小节从 q=15/2 开始。按小节编号换拍时从该小节线开始，最后一个小节可以截短。
- `position = 8;` 固定在 q=8。`position = { bar = 3; beat = 2; offset = lib.eighth; };` 跟随第三小节第二拍组，距组首半个四分音符。省略 `beat` 和 `offset` 时从第一组组首开始。速度和 q 可使用整数或 Nix 有理数。
- 拍号和速度都要覆盖起点。同类标记不能重合。仅最后一段渐变的终点可以恰好落在乐谱结束处。普通变速点和换拍点都须落在曲内。名称是会话用来识别标记的依据。
- 普通 `tracks` 属性集继续使用已有谱面。也可写成 `tracks = grid: { ... };`，使用 `grid.measure 2` 取得第二小节的 `start`、`span` 和 `beats`。每组的 `at` 相对于小节开头，`span` 是该组时长。工程长度由生成后的各轨决定。

## 可选实验 · 弱起、短小节与固定换拍点

下列字段可分别使用。长度均以四分音符计，弱起与显式短小节的长度应大于零且小于名义小节长度。

```nix
meters = {
  start = { bar = 0; pickup = 1; denominator = 4; groups = [ 1 1 1 1 ]; };
  cut = { q = lib.time.fraction 5 2; denominator = 4; groups = [ 1 1 1 ]; };
  brief = { bar = 3; short = lib.time.fraction 3 2; denominator = 8; groups = [ 3 3 ]; };
  eleven = { bar = 6; denominator = 8; groups = [ [ 3 2 ] [ 3 3 ] ]; };
};
```

- `pickup` 只用于第 0 小节，保留拍号末段。上例 q=0 是第 0 小节第 4 拍，q=1 进入第 1 小节。若弱起从拍组中间开始，显式偏移从该组名义起点算，省略时从可演奏部分开始。
- `q` 固定换拍点，须大于零，与 `bar` 二选一。在小节中途会截断前一小节，上例第 2 小节从 q=5/2 开始。`short` 只缩短标记所在小节，保留起始部分，下一小节恢复名义长度。弱起与短小节不会自动补偿。固定换拍点不得切入已声明的弱起或短小节。
- 嵌套列表表达多层分组。上例的 11/8 有两个可定位拍组，组内 `children` 的 `at` 相对父组，重音由生成器决定。`grid.measure n` 提供名义长度 `nominalSpan` 和实际长度 `span`。`grid.bars q` 用 `stop` 标出曲末，保留末小节原有拍组。`grid.slices q` 同时裁切末小节的长度和拍组。见[可运行示例和边界说明](../experiments/013-meter.md)。

## 可选实验 · 渐快和渐慢

在速度标记上加 `ramp`，从该点线性改变 BPM，直到下一速度标记。可使用以下速度表，乐谱长度至少为 11 个四分音符。

```nix
tempos = {
  start = { position = 0; bpm = 120; };
  fall = { position = 4; bpm = 120; ramp = "q"; };
  rise = { position = 8; bpm = 60; ramp = "seconds"; };
  land = { position = 11; bpm = 120; };
};
```

`"q"` 让每个四分音符内的 BPM 变化量相同，`"seconds"` 让每秒的变化量相同。两者都按音乐位置指定终点。省略时保持当前速度直到下一标记。若移动或插入标记，渐变会指向重新排序后的下一点。最后一个标记不能声明渐变，否则报告 `missing-ramp-end`。终端调整已有标记的速度或位置会保留其渐变。见[示例、时长对照和精度说明](../experiments/013-curves.md)。

渐变恰好在曲末结束时，跨过曲末的持续音按终点速度计时。MIDI 在该位置写入目标速度。一次提交两个标记可用 Nix 或 JSON 草稿。终端逐条输入时，可先在曲内建立渐变，再把终点移到曲末。另见[手写实验中两种渐变的改谱对照](../experiments/019-time.md)。

## timings

从仓库根目录执行。要检查其他工程，可替换工程路径，省略地址时列出全部事件。

```sh
cli=experiments/nixscore/workbench.py
project=experiments/nixscore/examples/handwriting/interval.nix
python -B "$cli" "$project" timings lead/walk/bridge
```

`scoreEnd` 是乐谱末端。`rate` 是采样率。每个时刻包含以四分音符计的 `q`、距曲首的 `seconds` 以及从 0 开始的绝对帧 `frame`。非整数 q 用分子和分母保留精度。

| 字段 | 读法 |
| --- | --- |
| `location`、`bpm` | 起音所在小节、拍组、组内偏移和瞬时 BPM |
| `start`、`scoreOff` | 生效起音和按谱面时值推算的结束 |
| `keyOff`、`releaseAt` | 应用按键比例等演奏规则后的松键和考虑踏板后的释放起点 |
| `voiceEndFrame` | 单音释放结束的右边界，不计混音效果尾音 |

静音事件用 `muted` 标出，仍显示排定时间。检查会话时，在 `timings` 前加 `--session 会话文件`。长工程可在末尾加 [`--stream`](stream.md)。检查时留意 `issues` 中的冲突。

<a id="output-length"></a>
### 预估 WAV 长度

`timings --summary` 不合成波形，给出整首的排定时间，不能同时指定单音地址。与 `render` 一样，可选 `--bus` 指定混音图里启用的节点或输入，也可加 `--stream` 使用流式长度限制。

```sh
cli=experiments/nixscore/workbench.py
project=experiments/nixscore/examples/handwriting/sound.nix
python -B "$cli" "$project" timings --summary
python -B "$cli" "$project" timings --summary --bus @lead
```

- `tracks` 按轨统计未静音的音符数 `voices`。各轨的 `lastKeyOffFrame`、`lastReleaseFrame`、`voiceEndFrame` 分别取最晚松键、最晚开始释放和最晚结束的帧，可能来自不同音。没有未静音的音时，三个值均为 `null`。`endingNotes` 列出同时到达该轨最晚结束帧的音符地址。
- `dryFrames` 取谱尾和所有轨道单音结束帧中的最大值。选总线也保留这段全曲时间，便于多个文件对齐。`routed` 表示该轨是否接入当前输出，未接入的轨仍可能决定干声长度。
- `tailFrames` 取所选输出上游最长路径的延迟或反馈尾音预算。`totalFrames` 等于 `dryFrames` 加 `tailFrames`，`seconds` 为对应的文件时长。未定义混音图时，`bus` 为 `null`，尾音预算为零。
- 文件可能有尾部静音，实际能听多久取决于信号。摘要无法预判静音、削波和其他合成失败。有编辑冲突时只返回 `issues`，退出码为 1。

## 终端操作

在[终端](../../experiments/terminal/README.md)中用 `:timeline` 查看标记。启用时间轴后，顶栏的 `3.2` 表示第三小节第二组，`q` 表示乐谱位置。可用 `:seek bar 3`、`:seek 15/2` 或 `:seek sec 4.5` 定位。卷帘过密时用 `+` 放大。

卷帘上方的 BAR 行显示小节，蓝色拍号表示具名标记。BPM 行显示标记速度和名称，`→q` 与 `→s` 表示按拍或按秒渐变。顶栏显示光标处的瞬时 BPM，最多保留三位小数。点击标记或输入 `:timeline` 打开标记列表，↑ ↓ 选择，Enter 定位，Esc 返回。过密时用列表访问被遮住的标记。

- 拖动标记后松开鼠标可预览，列表中也可按 ← → 逐步移动。绑定小节的拍号按小节移动，固定 q 的拍号和速度每步移动 1/12 个四分音符。弱起固定在开头。固定标记仍按 q 保存，跟随标记按目标小节、拍组和组内偏移保存。
- 选中速度标记，`+`、`-` 调整 1 BPM。`c` 在保持、按拍渐变、按秒渐变之间循环预览。`f` 固定当前位置，`g` 改为跟随所在拍组。切换绑定保留当前位置，下一次换拍时两种绑定可能产生不同结果。

| 意图 | 命令 |
| --- | --- |
| 修改起始速度 | `:tempo 110` |
| 先在第 3 小节放置终点 | `:tempo 60 at bar 3 as slow` |
| 从第 2 小节按拍渐慢到下一标记 | `:tempo 120 at bar 2 ramp q as fall` |
| 改成按秒渐慢 | `:tempo 120 at bar 2 ramp seconds as fall` |
| 保留该点，取消渐变 | `:tempo 120 at bar 2 ramp step as fall` |
| 跟随第三小节开头 | `:tempo 90 at bar 3 as slow` |
| 跟随第三小节第二组，距组首半个四分音符 | `:tempo 90 at bar 3 beat 2 offset 1/2 as slow` |
| 定位到该拍组内的位置 | `:seek bar 3 beat 2 offset 1/2` |
| 将同一个标记改为固定位置 | `:tempo 90 at q 8 as slow` |
| 从第二小节起使用 3/4 | `:meter 3/4 at bar 2` |
| 从第二小节起使用分组的 7/8 | `:meter 7/8 2+2+3 at bar 2 as turn` |
| 把起始 4/4 改为一拍弱起 | `:meter 4/4 at bar 0 pickup 1 as start` |
| 在固定位置换拍 | `:meter 3/4 at q 5/2 as cut` |
| 只保留 6/8 的第一组 | `:meter 6/8 3+3 at bar 3 short 3/2 as brief` |
| 删除具名标记 | `:tempo drop slow`、`:meter drop turn` |

每条命令单独验证，创建渐变时先提交曲内终点。省略 `ramp` 时沿用已有速度标记的曲线设置，新标记默认保持。拍号命令替换整个定义，嵌套分组用 Nix 或 JSON 草稿输入。省略 `as 名称` 时，优先替换该位置的同类标记，空位置自动命名。省略分组时每个分母单位单独成组，如需两组的 6/8，写 `:meter 6/8 3+3 at bar 2`。

输入命令后检查变化列表。乐谱时长不含释放与混音尾音。音符列表按地址比较音符属性、静音和起止帧，不统计总线效果引起的变化。`a` 听当前版，`b` 听草稿，均从同一段音乐的起点开始。Enter 提交，Esc 放弃。`u`、`r` 可整次撤销、重做。`:w` 将变更与单音手调、力度规则一起另存，保留原 Nix 文件。

## 修复标记冲突

换拍使某一组消失时会报告 `missing-beat`，组内偏移超出新范围时会报告 `outside-beat`。终端在 REPAIR 面板列出原坐标和候选位置。↑ ↓ 切换冲突，← → 为当前项选择方案。所有冲突选好后按 Enter 重新求值，再按 `a`、`b` 对听。预览中按 Enter 提交，Esc 返回选择。修复面板中按 Esc 放弃整份草稿。

| 选择 | 结果 |
| --- | --- |
| `fixed` | 固定为修改前已解析的 q。新建标记或仅凭旧会话无法确定原位置时不提供 |
| `group` | 指向保留下来的边界拍组，偏移越界时回到该组的可演奏起点 |
| `next` | 跟随下一小节开头 |
| `step` | 删除终点使最后一段渐变失去目标时，保留原位置和 BPM，改为保持速度 |

打开旧会话或 `:reload` 时，如果原工程已改写被编辑的标记，面板会报告 `changed-marker`。先比较原定义 `expected`、工程现值 `current`、会话修改 `after`。选择 `discard` 放弃该处修改，`reapply` 把整个修改重新应用到同名标记，或 `target 名称` 改指另一个没有局部修改的同类标记。改指会替换目标的完整定义，包括坐标。若修改是删除，改指会删除目标。所有操作仅作用于会话。

启动时修复的 A 版是当前工程原谱，取消修复会退出。重载时 A 版是重载前的工程，取消会保留原视图。成功重载会清空撤销历史。用 `:w` 另存修复结果。普通换拍和修复可以一起撤销。

选项仍须通过整谱验证。目标重合、超出乐谱、起始标记缺失或单音编辑失效都会阻止提交。先换一个选择，或取消后按报告调整标记和单音编辑。程序不会自动选择最近的音符。

## 命令行

沿用[手册](../manual.md#first-score)的 `cli`、`project` 和 `outdir` 变量。以下命令适用于至少三小节且没有其他同位置标记的 4/4 工程。已有标记可按原名称替换。先检查标记表，再预览 JSON 草稿。

```sh
python -B "$cli" "$project" timeline
python -B "$cli" "$project" timeline --cursor 8 --draft - --save "$outdir/time.json" <<'JSON'
{
  "meters": { "turn": { "bar": 2, "denominator": 4, "groups": [1, 1, 1] } },
  "tempos": { "slow": { "position": { "bar": 3 }, "bpm": 90 } }
}
JSON
python -B "$cli" "$project" --session "$outdir/time.json" render "$outdir/time.wav"
```

省略 `--save` 只做预览。把标记值设为 `null` 即可删除。`check` 分别报告单音修改数 `changes` 和存在时间编辑时的 `markerChanges`。`timeline --cursor 9` 显示解析后的标记、保存的修改，以及 q=9 的 `cursorSeconds` 与瞬时 `cursorBpm`。JSON 草稿替换完整定义，需显式保留 `ramp`。`diff` 只列单音层。`listen` 的音频和差分按经过的秒数对齐，图形使用 B 版时间轴。仅改变绑定且声音相同时无需生成差分页。

如草稿有冲突，`timeline` 以状态码 1 返回，`issues` 中的 `options` 列出选择。按标记类型和名称传入 `--repair`，每处冲突都需显式指定。下例假设已有会话中的 `slow` 指向第二小节第四拍，草稿将该小节改成三拍。将文件名替换为实际路径，或用[可复跑的换拍实验](../experiments/011-marker-review.md)生成输入。

```sh
python -B "$cli" "$project" --session "$outdir/before.json" timeline \
  --draft "$outdir/turn.json" --repair - --save "$outdir/fixed.json" <<'JSON'
{"tempos":{"slow":"fixed"}}
JSON
```

旧会话与工程冲突时，先用 `--session 旧会话 timeline` 查看，再加 `--repair`，省略 `--draft`。例如 `{"tempos":{"slow":"target bridge"}}` 把原修改转到 `bridge`。保存后将依据新工程复核标记。原会话文件不会被覆盖。

## 范围与示例

全曲共用一条时间轴，暂不支持分轨拍号。终端与默认渲染限 60 秒。[流式导出](stream.md)可按完整速度表换算长工程的试听范围。固定帧延迟沿用[起始速度](sound.md#bus)，按拍自动化读取全曲速度表。

MIDI 以 480 PPQ 导出，每四分音符的微秒数取整。渐变近似为一系列恒速段，导出报告中的 `approximation` 给出渐变段数 `steps`、累计时间误差预算 `limitUs`、估算最大偏差 `maxErrorUs` 和文件回读音符起止及末尾的最大偏差 `readbackMaxEventErrorUs`。单位为微秒。默认预算 100 微秒，最多 8192 段渐变近似。若细分到一个 tick 仍不满足预算，或超过段数上限，导出会失败。可延长渐变区间、减小速度跨度或使用 WAV。详见[误差测量](../experiments/013-curves.md)。

弱起编号、短小节长度、拍组、名称与绑定只保留在工程或会话。拍号分母不是 2 的幂、拍位无法用整 tick 表示等情况会阻止 MIDI 导出，仍可单独导出 WAV。

[Sketch · Time](../../experiments/nixscore/examples/timeline/project.nix) 用跨变速点的长音演示跟随小节。[Group Pulses](../../experiments/nixscore/examples/timeline/groups.nix) 每组生成一个音。将 7/8 的分组从 2+2+3 改成 3+2+2，第二和第三个音都会推迟一个八分音符，小节长度不变。两份示例均由 ChatGPT（Codex）编写。

[Cut and Count](../../experiments/nixscore/examples/timeline/accents.nix) 把弱起、短小节和嵌套重音串成一个节奏练习。[Sketch · Curves](../../experiments/nixscore/examples/timeline/curves.nix) 用跨段长音演示两种速度渐变和自动化。两份示例均由 ChatGPT（Codex）编写。
