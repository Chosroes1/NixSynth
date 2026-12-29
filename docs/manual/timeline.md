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

- 小节与拍组从 1 开始。位置 q 从 0 开始，以四分音符为单位。BPM 始终按四分音符计。6/8 拍每分钟 80 个附点四分音符应填 120。
- 拍号的分子等于 `groups` 之和。第二小节为 7/8，分为 2、2、3 个八分音符，第三小节从 q=15/2 开始。仅支持在小节线换拍，最后一个小节可以截短。
- `position = 8;` 固定在 q=8。`position = { bar = 3; beat = 2; offset = lib.eighth; };` 跟随第三小节第二拍组，距组首半个四分音符。省略 `beat` 和 `offset` 时从第一组组首开始。速度和 q 可使用整数或 Nix 有理数。
- 拍号和速度都要覆盖起点。同类标记不能重合，所有标记须落在乐谱结束之前。名称是会话用来识别标记的依据。
- 普通 `tracks` 属性集继续使用已有谱面。也可写成 `tracks = grid: { ... };`，使用 `grid.measure 2` 取得第二小节的 `start`、`span` 和 `beats`。每组的 `at` 相对于小节开头，`span` 是该组时长。工程长度由生成后的各轨决定。

## 终端操作

在[终端](../../experiments/terminal/README.md)中用 `:timeline` 查看标记。启用时间轴后，顶栏的 `3.2` 表示第三小节第二组，`q` 表示乐谱位置。可用 `:seek bar 3`、`:seek 15/2` 或 `:seek sec 4.5` 定位。卷帘过密时用 `+` 放大。

卷帘上方的 BAR 行显示小节，蓝色拍号表示具名标记。BPM 行显示速度和名称。点击标记或输入 `:timeline` 打开标记列表，↑ ↓ 选择，Enter 定位，Esc 返回。过密时用列表访问被遮住的标记。

- 拖动标记后松开鼠标可预览，列表中也可按 ← → 逐步移动。拍号按小节移动，速度按 1/12 个四分音符移动。固定标记仍按 q 保存，跟随标记按目标小节、拍组和组内偏移保存。
- 选中速度标记，`+`、`-` 调整 1 BPM。`f` 固定当前位置，`g` 改为跟随所在拍组。切换绑定保留当前位置，下一次换拍时两种绑定可能产生不同结果。

| 意图 | 命令 |
| --- | --- |
| 修改起始速度 | `:tempo 110` |
| 跟随第三小节开头 | `:tempo 90 at bar 3 as slow` |
| 跟随第三小节第二组，距组首半个四分音符 | `:tempo 90 at bar 3 beat 2 offset 1/2 as slow` |
| 定位到该拍组内的位置 | `:seek bar 3 beat 2 offset 1/2` |
| 将同一个标记改为固定位置 | `:tempo 90 at q 8 as slow` |
| 从第二小节起使用 3/4 | `:meter 3/4 at bar 2` |
| 从第二小节起使用分组的 7/8 | `:meter 7/8 2+2+3 at bar 2 as turn` |
| 删除具名标记 | `:tempo drop slow`、`:meter drop turn` |

省略 `as 名称` 时，优先替换该位置的同类标记，空位置自动命名。省略分组时每个分母单位单独成组，如需两组的 6/8，写 `:meter 6/8 3+3 at bar 2`。

输入命令后检查变化列表。乐谱时长不含释放与混音尾音。音符列表按地址比较音符属性、静音和起止帧，不统计总线效果引起的变化。`a` 听当前版，`b` 听草稿，均从同一段音乐的起点开始。Enter 提交，Esc 放弃。`u`、`r` 可整次撤销、重做。`:w` 将变更与单音手调、力度规则一起另存，保留原 Nix 文件。

## 修复标记冲突

换拍使某一组消失时会报告 `missing-beat`，组内偏移超出新范围时会报告 `outside-beat`。终端在 REPAIR 面板列出原坐标和候选位置。↑ ↓ 切换冲突，← → 为当前项选择方案。所有冲突选好后按 Enter 重新求值，再按 `a`、`b` 对听。预览中按 Enter 提交，Esc 返回选择。修复面板中按 Esc 放弃整份草稿。

| 选择 | 结果 |
| --- | --- |
| `fixed` | 固定为修改前已解析的 q。新建标记或仅凭旧会话无法确定原位置时不提供 |
| `group` | 拍组消失时改指该小节最后一组的开头。偏移越界时回到该组开头 |
| `next` | 跟随下一小节开头 |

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

省略 `--save` 只做预览。把标记值设为 `null` 即可删除。`check` 分别报告单音修改数 `changes` 和存在时间编辑时的 `markerChanges`。`timeline` 显示解析后的标记和保存的修改。`diff` 只列单音层。`listen` 的音频和差分按经过的秒数对齐，图形使用 B 版时间轴。仅改变绑定且声音相同时无需生成差分页。

如草稿有冲突，`timeline` 以状态码 1 返回，`issues` 中的 `options` 列出选择。按标记类型和名称传入 `--repair`，每处冲突都需显式指定。下例假设已有会话中的 `slow` 指向第二小节第四拍，草稿将该小节改成三拍。将文件名替换为实际路径，或用[可复跑的换拍实验](../experiments/011-marker-review.md)生成输入。

```sh
python -B "$cli" "$project" --session "$outdir/before.json" timeline \
  --draft "$outdir/turn.json" --repair - --save "$outdir/fixed.json" <<'JSON'
{"tempos":{"slow":"fixed"}}
JSON
```

旧会话与工程冲突时，先用 `--session 旧会话 timeline` 查看，再加 `--repair`，省略 `--draft`。例如 `{"tempos":{"slow":"target bridge"}}` 把原修改转到 `bridge`。保存后将依据新工程复核标记。原会话文件不会被覆盖。

## 范围与示例

全曲共用一条时间轴，暂不支持连续渐变、弱起或局部拍号。仍有 60 秒渲染限制。固定帧延迟沿用[起始速度](sound.md#bus)，按拍自动化读取全曲速度表。MIDI 以 480 PPQ 导出，速度取整到微秒，拍组、名称与绑定只保留在工程或会话。拍号分母不是 2 的幂、拍位无法用整 tick 表示等情况会阻止 MIDI 导出，仍可单独导出 WAV。

[Sketch · Time](../../experiments/nixscore/examples/timeline/project.nix) 用跨变速点的长音演示跟随小节。[Group Pulses](../../experiments/nixscore/examples/timeline/groups.nix) 每组生成一个音。将 7/8 的分组从 2+2+3 改成 3+2+2，第二和第三个音都会推迟一个八分音符，小节长度不变。两份示例均由 ChatGPT（Codex）编写。
