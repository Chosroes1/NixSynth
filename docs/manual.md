# NixSynth 用户手册

NixSynth 是一个用 Nix 定义乐谱、乐器和混音的合成器。终端编辑器和命令行工具读取相同的工程与会话，支持在终端编辑、试听，在命令行检查和导出。

[运行环境](#setup) · [工程结构](#first-score) · [终端编辑](#play) · [演奏规则](#rules) · [会话与导出](#export) · [故障排查](#help) · [示例](#examples) · [许可证](#license)

## 1. 功能与文件

| 对象 | 用途 | 参考 |
| --- | --- | --- |
| 乐谱 | 定义音符、节奏、片段长度、重复变奏和多轨编排 | [Nix 乐谱](manual/score.md) |
| 音高与调律 | 可选实验，用 Hz、音分、频率比和音级写谱，支持微分音卷帘、逐音编辑和连续音高 | [调律](manual/tuning.md) · [滑音、弯音和颤音](manual/pitch.md) |
| 演奏法 | 可选实验，逐音强弱和按键比例、具名连奏、轨道延音踏板 | [写谱、编辑与 MIDI](manual/expression.md) |
| 乐器 | 为每个音生成声音，设置波形、包络、声像和单音效果 | [合成参数](manual/sound.md#pluck) |
| 混音图 | 合并轨道，处理共享效果和增益自动化 | [总线与自动化](manual/sound.md#bus) |
| 编辑会话 | 单独保存局部修改、规则和选择依据，重新加载时检查目标 | [会话与导出](#export) |

工程入口是 `.nix` 文件，可以引用其他 Nix 模块和数据文件。会话是依赖原工程的 JSON 文件。归档可编辑工程时，应同时保留入口、引用文件和会话。WAV 保存最终声音，MIDI 保存可交换的演奏事件。

工程可使用固定 BPM 或[全曲时间轴](manual/timeline.md)。终端与默认命令允许乐谱及单音乐器尾音合计最长 60 秒。[流式 WAV 导出实验](manual/stream.md)支持最长 20 分钟的工程，可按秒、拍或采样帧截取试听。混音图另有延迟尾音限制。当前版本支持离线合成与终端试听，尚未实现录音、实时 MIDI 输入和外部插件宿主。

<a id="setup"></a>
## 2. 运行环境

命令从仓库根目录在 Bash 中执行。工程和草稿会执行 Nix 表达式，只加载可信文件。

| 功能 | 依赖 |
| --- | --- |
| Nix 求值 | Nix，启用 `nix-command` |
| 命令行工具、终端和音频渲染 | 另需 Python 3、NumPy、SoundFile 和 libsndfile |
| 终端播放 | 默认 mpv，可用 `--backend sdl` 选择已安装的 SDL3 |
| MIDI 文件读写、完整测试 | 另需 Mido |
| 离线试听页 | 浏览器。Node.js 仅用于自动化网页测试 |

已验证的环境为 Arch Linux x86_64、Nix 2.36.1、Python 3.14.10、NumPy 2.5.5、SoundFile 0.14.0、Mido 1.3.3。以下命令分别检查 Nix、音频依赖和可选的 MIDI 依赖。

```sh
nix eval --json --expr '1 + 1'
python -B -c 'import numpy, soundfile; print(soundfile.__libsndfile_version__)'
python -B -c 'import mido'
```

若 Nix 提示未启用 `nix-command`，可在当前 shell 设置环境变量，后续 Python 进程会继承该设置。

```sh
export NIX_CONFIG="${NIX_CONFIG:+$NIX_CONFIG
}extra-experimental-features = nix-command"
```

运行 `experiments/nixscore/verify.sh` 可检查乐谱求值、渲染、编辑与终端操作。默认测试使用仓库内的素材，播放使用空设备。`--assets` 另需本地参考 MIDI。

<a id="first-score"></a>
## 3. 工程结构与加载

入口可直接返回工程属性集，也可定义接收 `{ lib }` 的函数。加载器为函数传入[作曲函数库](../experiments/nixscore/compose.nix)。常用的 `lib.project` 接口接受以下字段。

| 字段 | 含义 |
| --- | --- |
| `id` | 用于匹配会话的稳定工程标识 |
| `title` | 终端显示的标题 |
| `bpm` | 固定速度，每分钟四分音符数，正整数 |
| `timeline` | 与 `bpm` 二选一，定义具名拍号、分组和速度标记，可声明弱起、短小节和渐变速度。可将 `tracks` 写成读取小节信息的函数 |
| `tracks.<轨道名>.score` | 该轨的乐谱。各轨同起，工程跨度取最长轨 |
| `tracks.<轨道名>.instrument` | 可选的乐器与默认参数，省略时使用拨弦 |
| `mix` | 可选的混音函数，定义节点和输出 |

下面是可独立保存为 `project.nix` 的最小工程。`lib.line` 按列表顺序安排各步，`lib.note` 接收事件名、音高和拍数。

```nix
{ lib }:
lib.project {
  id = "single-note";
  title = "Single Note";
  bpm = 96;
  tracks.main = {
    score = lib.line "phrase" [ (lib.note "tone" lib.pitches.C4 1) ];
    instrument = lib.instrument "pluck" { decay = 0.5; };
  };
}
```

下文沿用同一组 shell 变量。`project` 可替换为任意工程入口，包括[随附示例](#examples)。`outdir` 是本次导出的独立目录。

```sh
project=project.nix
cli=experiments/nixscore/workbench.py
studio=experiments/terminal/studio.py
mkdir -p out
outdir=$(mktemp -d out/render-XXXXXX)
printf '%s\n' "$outdir"
python -B "$cli" "$project" check
python -B "$cli" "$project" inspect
```

`check` 返回事件数、修改数、冲突和待确认的规则组。`inspect` 列出轨道、工具、规则和事件。每个事件的 `target` 是命令行使用的完整地址。同刻同音高的音符也可拥有不同地址。

用 `python -B "$cli" "$project" timings` 检查每个音的[拍位、秒数和采样帧](manual/timeline.md#timings)。可在命令末尾追加事件地址，单独查看一个音的松键、踏板延音和释放。

想知道导出的 WAV 会有多长，可用 [`timings --summary`](manual/timeline.md#output-length) 查看乐谱末端、各轨单音结束位置和总线尾音。

用 `python -B "$cli" "$project" pitches` 检查每个音的[最近音名、基频和 MIDI 键](manual/tuning.md#pitches)。也可在 `pitches` 后追加一个事件地址。想从空白文件写旋律，可从[用 C4、D4 写两小节](experiments/019-pitches.md)开始。

<a id="play"></a>
## 4. 终端编辑

```sh
python -B "$studio" --project "$project"
```

建议终端至少 80 列、24 行。冒号命令按 Enter 执行。

| 操作 | 按键或命令 |
| --- | --- |
| 播放或暂停、停止并归零、切换循环 | 空格、`0`、`L` |
| 定位到拍位、小节或秒 | `:seek 17/2`、`:seek bar 3`、`:seek sec 4.5`，拍位从 0 开始，小节从 1 开始 |
| [拖动时间标记、试改拍号与速度、修复冲突](manual/timeline.md) | `:timeline`、`:meter 3/4 at bar 2`、`:tempo 90 at bar 3` |
| 卷帘、事件表、来源树、轨道 | `1`、`2`、`3`、`4` |
| 选音、切轨、切换同源实例 | ← →、↑ ↓、`[` 和 `]` |
| 缩放、平移 | 滚轮或 `+` / `-`，拖动网格空白处 |
| 切换当前轨静音或独听 | `:mute`、`:solo`，也可在命令后指定轨道名 |
| 进入编辑、选择参数、调值 | `i`、Tab、↑ ↓ |
| 编辑时移动起音 | ← →，每次 1/12 拍 |
| 保持时长或谱面终点 | 编辑时按 `k` 切换。锁定谱面终点移动后，按 `S` 保留步骤或按 `F` 固定结果 |
| 微分音与逐音曲线 | 普通模式按 `V` 放大纵轴。编辑中按 `t` 输入 `cents=25 glide=50 vib=5,12`，Enter 预览。详见[音高手册](manual/pitch.md) |
| 强弱曲线 | 编辑中按 `t` 输入 `gain=0:0.1,0.5:1,1:0.3`，Enter 预览。详见[演奏法](manual/expression.md) |
| 固定时长、恢复继承 | 编辑时按 `g`，输入正整数或分数后按 Enter 预览。大写 `G` 恢复继承时长 |
| 切换固定音高与相对移调、恢复字段继承 | `p`、Backspace |
| 对比编辑前与草稿、提交或取消 | `a` / `b`、Enter / Esc |
| 撤销、重做 | `u`、`r` |
| 查看定义位置、重载工程、查看缓存 | `:source`（需源码位置提示）、`:reload`、`:cache` |
| 另存会话、保存退出、退出、放弃修改退出 | `:w`、`:wq`、`:q`、`:q!` |
| 帮助 | `?` 或[终端命令参考](../experiments/terminal/README.md) |

Enter 将编辑提交到当前会话。`:w` 在 `out/sessions/` 中新建 JSON 文件。原始 Nix 文件保持不变，撤销历史、布局和试听状态只在当前进程中有效。

普通工程默认平移。切换到 `KEEP OFF` 或 `KEEP SCORE OFF` 后，移动起音会保持原来的谱面终点（起音加谱面时长）。向右移动会缩短时长，向左移动会延长时长。启用[按键比例或连奏](manual/expression.md)后，实际松键可能随之移动。

- **保留步骤**　大写 `S` 提交有序操作。用 `:gestures` 复核当前音的每一步。之后继续编辑此音，Enter 默认保留步骤。按 `:w` 时含有步骤且没有逐音音高或强弱曲线实验修改的会话使用实验标识 `nixscore-gesture-study-1`，需用支持该实验的版本重开。
- **固定结果**　大写 `F` 把当前音的时间步骤合并成相对起音偏移和手调时长。只有平移时保留原时长的继承关系。若有锁定谱面终点或手调时长，改长原型后时长仍固定。
- **复核冲突**　初次锁定谱面终点移动后，Enter 会提示选择。Esc 取消整次编辑。若重开后某一步无效，先用 `:review N` 查看第 N 条修改，`:gestures` 查看步骤，`:dropstep N K` 仅移除其中第 K 步，`u` 可撤销。两种编号均从 1 开始。

<a id="rules"></a>
## 5. 选区、修改和演奏规则

修改共享乐句会影响所有引用它的实例。只改某次演奏时，可在终端选中对应音符，或用命令行按 `target` 指定目标。

- `m` 切换当前音的标记。`:select track`、`:select siblings`、`:select all` 和 `:select clear` 分别选择当前轨、同源音、全部音符或清空选区。
- `:tools` 列出工程提供的工具。`:tool 名称` 对当前选区计算一次，提交后保存逐音结果。
- `:rule 名称` 绑定工程定义的力度规则，重载时根据原谱重算。加 `family` 可跟踪本轨同原型、同事件名的实例。`:members` 查看成员，`:refresh 名称` 预览新增成员，Enter 确认。
- `:why` 显示力度计算过程。`:bypass 名称` 和 `:enable 名称` 分别旁通和恢复规则。

音高、力度、时值和起音的组合变换可以直接写入 Nix 工程，见[乐谱变换](manual/score.md#variation)、[时值规则](experiments/007-articulation.md)和[起音规则](experiments/008-onset.md)。早期独立实验的 `onset-study-1` 等文件依赖各自的函数表，不能直接传给普通工程。当前 `gesture` 保存的 `nixscore-gesture-study-1` 支持普通工程的 `--session`。

### 命令行只读选区

从 `inspect` 复制事件地址。以下用 ChatGPT（Codex）原创的 Sketch 查同刻音、乐句内的音和同源实例。可在 `select` 前加 `--session 会话路径`。

```sh
cli=experiments/nixscore/workbench.py
p=experiments/nixscore/examples/sketch.nix
python -B "$cli" "$p" select --chord bells/a/water/left
python -B "$cli" "$p" select --range 1/2 2 --track bells --occurrence a
python -B "$cli" "$p" select --family bells/a/water/left
```

`--chord 地址` 取该音的生效起音，第一条等同于 `--at 1`。`--range 起 终` 只看起音，含起点、排除终点。三者至多选一个，默认跨轨。可叠加 `--track`、`--pattern`、`--occurrence`、`--identity` 和 `--family 地址`，同时满足才入选。至少给一个条件。最后一条选出同轨、同原型、同事件名的三次演奏，包括移调的一次。

`query` 列出条件，`members` 保留静音音符和同刻同音的独立地址。用 `target` 继续查 `trace`。有会话冲突时检查 `issues` 和退出码。选区仅反映本次求值，详见[选区实验](experiments/017-selection.md)。

### 多音操作

用 `batch` 代替 `select` 并加 `--invert up`、`--transpose 2` 或 `--shift 1/3`，即可预览转位、移调或平移。终端可用 `:batch invert up chord`，按 `a`、`b` 对听。关于保存、撤销和原谱变化后的复核，见[固定选区的多音操作](manual/batch.md)。

<a id="export"></a>
## 6. 会话与导出

命令行格式为 `workbench.py 工程路径 [--session 会话路径] 子命令 [参数]`。结果以 JSON 写入标准输出，错误信息写入标准错误。输出文件使用新路径，父目录需已存在。

### 保存与恢复

从 `inspect` 的 `events[].target` 复制目标地址。下例地址对应第 3 节的最小工程。`trace` 显示原始值、变换步骤和生效值，`edit` 保存修改，`diff` 列出变化。

```sh
target=main/phrase/tone
session="$outdir/edit.json"
python -B "$cli" "$project" trace "$target"
python -B "$cli" "$project" edit "$target" --transpose 3 --save "$session"
python -B "$cli" "$project" --session "$session" diff
python -B "$studio" --project "$project" --session "$session"
```

`--transpose 3` 在继承音高上升高三个半音。`--pitch 63` 将音高固定为 MIDI 63。其他字段包括 `--velocity`、`--pick`、`--shift` 和 `--mute`。在已有会话上继续修改时，将 `--session` 放在 `edit` 前，用 `--save` 指定新文件。

用 `gesture` 预览单音编辑。步骤从当前生效值开始，按书写顺序执行。`move` 平移，`lock` 移动起音并保留当前谱面终点，`gate` 设置谱面时长。数值使用整数或分数。下面的两步让起音回到原位，谱面终点推迟 1/12 拍。起音须始终在工程内，时长须始终为正。

```sh
python -B "$cli" "$project" gesture "$target" move=1/12 lock=-1/12
```

结果的 `steps` 列出本次步骤，`timing` 列出前后的起音和谱面终点，`snapshot` 给出合并后的局部编辑。用 `--keep-steps --save 新文件.json` 保存可重放的步骤，或用 `--freeze --save 新文件.json` 固定结果。初次保存含 `lock` 的编辑需显式选择。对已有步骤的音，`gesture` 默认追加，`--freeze` 可单独使用来合并已有步骤。

重开后用 `trace` 查看 `gestureReport`，用 `review` 检查失效绑定和失败步骤。`drop-step 目标地址 步骤编号 --save 新文件.json` 移除一步并重新验证。若尚有冲突，输出会话保留其余修改，命令返回 1，试听和导出仍会暂停。详见[单音编辑实验](experiments/012-nixscore-plan.md)。

<a id="mix"></a>
### 输出格式

`render` 和 `midi` 省略 `--session` 时导出原工程。`listen` 使用会话生成修改前后的对比页。下列命令沿用上面的会话路径，也可改用终端保存的 JSON。

```sh
python -B "$cli" "$project" --session "$session" render "$outdir/mix.wav"
python -B "$cli" "$project" --session "$session" midi "$outdir/score.mid"
python -B "$cli" "$project" --session "$session" listen "$outdir/listen"
```

| 输出 | 内容 |
| --- | --- |
| WAV | 44.1 kHz、双声道、24 位 PCM。含混音图的工程可在输出路径后加 `--bus 节点名` 或 `--bus @轨道名` 导出指定信号 |
| MIDI | 最多 16 轨，480 PPQ，保留可表示的速度、拍号、音高、时刻、力度与[CC64 踏板](manual/expression.md#midi-交换)。渐变按[时间误差预算](manual/timeline.md#范围与示例)拆成分段恒速。拍组和标记绑定保留在工程中。音色算法、效果和编辑关系只保存在工程中 |
| `listen/listen.html` | 内嵌原版 A、修改版 B 及差分 B − A，按 `1`、`2`、`3` 切换 |

长工程使用 `check --stream`、`inspect --stream` 和 `render 新文件.wav --stream`。例如在导出命令后加 `--seconds 58 64`，只写出第 58 秒到第 64 秒之间的声音。见[范围、音量与资源限制](manual/stream.md)。

<a id="help"></a>
## 7. 故障排查

| 现象 | 处理方法 |
| --- | --- |
| 修改 Nix 后终端未更新 | 执行 `:reload`。成功后保留编辑层、清除旧撤销历史。若求值失败或工程 ID 改变，保留旧视图 |
| 修改目标失效 | `:review N` 查看第 N 条修改，`:candidate N K` 定位候选。选中正确的音后执行 `:retarget N`，或用 `:drop N` 放弃该修改。冲突解决后再试听和导出 |
| 会话无法打开 | 检查工程 ID、入口文件和会话格式 |
| 降速后旧修改超过 60 秒 | 原谱仍在时限内时，用 `workbench.py 工程 --session 旧会话 review` 查找 `unplayable-edit` 和原因。确认后将 `review` 换成 `drop 事件地址 --save 新会话`，另存其余修改。解决冲突后再导出 |
| 无声或没有交互终端 | 检查播放器、`--silent`、静音和独听状态。`--preview Roll` 可打印界面后退出，`render` 可独立验证音频 |
| 输出已存在 | 指定新文件名或新目录 |
| MIDI 导出失败 | 确认音高可精确表示为标准整数键，微分音工程可[导出 WAV](manual/tuning.md) 或选择 [`--bend` 弯音近似](manual/pitch.md#midi-弯音近似)。逐音强弱曲线、具名连奏或同轨弯音与踏板请用 WAV。检查同轨同音是否重叠，起音、时值和标记位置乘以 480 后是否为整数，速度渐变是否过陡 |
| 超过渲染时限 | 分段编排，为释放尾音预留时间 |

<a id="examples"></a>
## 8. 示例工程

下面的路径均相对于仓库根目录，可作为第 3 节的 `project` 值。

| 工程 | 入口 | 内容 |
| --- | --- | --- |
| [欢迎来到月面旅行团](manual/moon-tour.md) | `experiments/nixscore/examples/moon-tour/project.nix` | [八小节 Nix 乐谱](../experiments/nixscore/examples/moon-tour/score.nix)，九轨合奏与变奏 |
| Sketch | `experiments/nixscore/examples/sketch.nix` | 重复、移调、局部编辑与力度规则 |
| First Ferry · 初渡 | `experiments/nixscore/examples/handwriting/ferry.nix` | [用 Vim 写一首三轨短曲，改一遍演奏，导出 WAV 和弯音 MIDI](experiments/019-ferry.md) |
| Kite | `experiments/nixscore/examples/handwriting/song.nix` | [用 Vim 从两小节写到双轨编曲](experiments/019-handwriting.md)，比较三种音符命名方式 |
| Footpath | `experiments/nixscore/examples/handwriting/names.nix` | [键盘输入音名，单音微调](experiments/019-pitches.md) |
| Footpath · Across the turn | `experiments/nixscore/examples/handwriting/pace.nix` | [为同一乐句加渐慢，比较两种写法](experiments/019-time.md) |
| Footpath · After the turn | `experiments/nixscore/examples/handwriting/sound.nix` | [换音色、调释放、单听回声](experiments/019-sound.md)，[比较三种单音增益](experiments/019-gain.md) |
| Kite · Four colors | `experiments/nixscore/examples/handwriting/colors.nix` | [同一乐句的四种调律](experiments/019-pitches.md#colors) |
| Sketch · Time | `experiments/nixscore/examples/timeline/project.nix` | 固定乐谱与跟随小节的降速点 |
| Still Water | `experiments/nixscore/examples/tuning/project.nix` | [平均律和纯律大三度对听](manual/tuning.md) |
| Silver Thread | `experiments/nixscore/examples/tuning/motion.nix` | [逐音弯音、滑音与颤音](manual/pitch.md) |
| After Rain | `experiments/nixscore/examples/touch/project.nix` | [逐音强弱、连奏与踏板](manual/expression.md) |
| Paper Fold | `experiments/nixscore/examples/fold.nix` | [和弦转位、乐句移位与固定成员复核](manual/batch.md) |
| Group Pulses | `experiments/nixscore/examples/timeline/groups.nix` | 按拍组生成节奏 |
| Brook | `experiments/nixscore/examples/tutorial/mix.nix` | 三轨编排与延迟返回 |
| Estuary | `experiments/nixscore/examples/estuary/production.nix` | 八轨混音与增量渲染 |

<a id="license"></a>
## 9. 许可证与署名

软件源代码采用 [GNU GPL 第 3 版](../LICENSE)（`GPL-3.0-only`）。《欢迎来到月面旅行团》为东方 Project 非官方二次创作，原曲由 ZUN 创作，MIDI 由 KR. Palto47 制作。原曲与随附谱面不适用软件许可证，详见[曲目使用说明](../experiments/nixscore/examples/moon-tour/README.md)。

《Brook》《Sketch》《Estuary》《Lanterns》等[原创教学与测试曲](../experiments/nixscore/examples/README.md)由 ChatGPT（Codex）为本项目编写。
