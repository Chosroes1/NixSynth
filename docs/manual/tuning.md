# 音高与调律

在普通工程中，用 `lib.tuning` 为每个音选择固定频率。可在同一和弦混用不同调律。支持命令行检查、会话复核、WAV 渲染和[终端微分音卷帘与连续音高](pitch.md)。

## 写法

原有的 `69`、`lib.pitches.A4` 都对应 440 Hz。小数 `69.5` 表示再升半个半音。要保留频率、音分或音级的写法，用下面的表达式。可将整段赋给 `tracks.main.score`。

```nix
let
  inherit (lib.tuning) hz cents ratio equal just scale;
  root = hz 440;
  quarter = equal { base = root; divisions = 24; };
  triad = just { base = root; ratios = [ [ 1 1 ] [ 5 4 ] [ 3 2 ] ]; };
  custom = scale { base = root; steps = [ 0 165 [ 5 4 ] [ 3 2 ] 925 ]; };
in lib.line "tuning" [
  (lib.note "anchor" root 1)
  (lib.note "up" (cents root 50) 1)
  (lib.note "same" (quarter 1) 1)
  (lib.note "down" (custom (-1)) 1)
  (lib.chord { low = ratio root 5 4; high = triad 2; } 2)
]
```

| 表达式 | 含义 |
| --- | --- |
| `hz 432` | 直接指定正频率，单位 Hz。裸数字始终指 MIDI 半音坐标 |
| `cents 69 (-25)` | 相对 A4 降 25 音分。每 1200 音分频率翻倍 |
| `ratio (hz 440) 3 2` | 频率乘以 3/2，得到 660 Hz。分子、分母均为正整数 |
| `quarter 1` | 将八度分成 24 个等音程，取基音上方一级，相当于升 50 音分 |
| `triad 2` | 取比值表第 2 级的 3/2，可自行指定纯律音程 |
| `custom (-1)` | 取前一个周期的末级，相对基音为 925 − 1200 = −275 音分 |

`base` 可用数字或嵌套调律表达式。三个音阶构造器都返回接收整数音级的函数。0 是基音，向上到表长或等分数进入下一周期，负数向下延伸。默认 `period = [ 2 1 ];`，可改为其他大于 1 的频率比。例如 `equal { base = 69; divisions = 13; period = [ 3 1 ]; }` 的第 13 级是 1320 Hz。

`just` 的 `ratios` 只用比值。`scale` 的 `steps` 混用音分数与比值。两表均从同度开始，相对基音严格递增，省略下一周期的首音。这里是相对基音的累计音程。最终频率限定在原合成器的 0–127 键音域内。

## 检查和修改

- `inspect` 中的 `pitchSource` 保存调律表达式的数据，`frequencyHz` 是送入乐器的频率，`pitch` 是以 A4 = 69 为基准的数值投影，可用于力度规则。检查原型、继承值与生效值用 `trace`。事件地址与频率相互独立。
- `lib.transpose 1` 对调律音升 100 音分。移动音级时直接改传给音阶函数的整数。用 `lib.mapNotes` 改写调律音时，可返回 `n // { pitch = lib.tuning.cents n.pitchSource 25; }`。这适用于已有调律来源的音符。
- 可保存力度、起音等修改。调律音使用 [`pitch` 命令或编辑中的 `t`](pitch.md) 修改音级、音分、固定频率和曲线。原有半音编辑命令仍会报告 `tuned-pitch-edit`。
- MIDI 默认仅接受可听事件的整数键，且实际频率须与该标准键的计算值完全相同。浮点末位有差异也可能拒绝，报错时不写文件。符合条件的调律音会在导出报告的 `omitted` 中列出 `pitchSource`。另可显式选择 [`--bend` 弯音近似](pitch.md#midi-弯音近似)。保留原工程与会话，交换实际声音请用 WAV。

<a id="pitches"></a>
## 查看音名、基频和 MIDI 键

从仓库根目录执行。第一条查看全曲，第二条只看指定的音。

```sh
cli=experiments/nixscore/workbench.py
p=experiments/nixscore/examples/handwriting/colors.nix
python -B "$cli" "$p" pitches
python -B "$cli" "$p" pitches lead/pure/arc/third
```

可在 `pitches` 前加 `--session 会话文件`，或在命令末尾加 `--stream` 使用长工程限制。遇到未解决的修改时，退出状态为 1，先看 `issues`。查询会列出当前实际生效的音符，未应用的修改不会混入。

| 字段 | 怎么读 |
| --- | --- |
| `origin` | 原型的数字键位或调律表达式。用 `trace` 查看从原型到当前演奏的变换 |
| `projection`、`baseHz` | 当前音高的半音坐标和乐器收到的基频。滑音和颤音会在基频上继续变化 |
| `nearestName`、`nearestKey`、`offsetCents` | 距离当前基频最近的标准键名、键号和相对它的音分偏移。键名沿用 `lib.pitches`，无法据此恢复原谱的升降拼写 |
| `midiKey`、`keyStatus` | 默认 MIDI 单音音高检查通过时返回整数键和 `exact`，其余情况返回 `null` 和原因 |
| `silent` | 音符被静音或力度为零。仍可检查音高，MIDI 导出会跳过该音 |

`nonstandard-frequency` 表示基频与标准键频率不完全相同。`fractional-projection` 表示基频相同，键位换算却没有精确落在整数上。`motion` 表示带有音高曲线。单音检查没有验证整份 MIDI 的节拍精度、重叠音和通道等约束。

上例的基频是 550 Hz，最近标准键为 `Cs5`，相差约 −13.69 音分。若直接按 73 号键演奏会丢失这个差别。可以[用 WAV 和弯音 MIDI 做对照](../experiments/019-pitches.md#colors)。

## Still Water 对听

原创示例由 ChatGPT（Codex）编写。从仓库根目录执行，先调低音量。

```sh
cli=experiments/nixscore/workbench.py
p=experiments/nixscore/examples/tuning
mkdir -p out
d=$(mktemp -d out/tuning-XXXXXX)
python -B "$cli" "$p/project.nix" inspect
python -B "$cli" "$p/pure.nix" trace solo/intervals/third
python -B "$cli" "$p/project.nix" render "$d/equal.wav"
python -B "$cli" "$p/pure.nix" render "$d/pure.wav"
mpv --no-config --volume=30 "$d/equal.wav" "$d/pure.wav"
```

两个版本开头依次示范 440 Hz、升 50 音分和升一个 24 等分律音级。后两音应听起来同高。第 4 秒开始比较大三度，第一版约 554.365 Hz，第二版 550 Hz。第 8 秒加入固定的 550 Hz 参考声部。留意第一版每秒约四次的强弱起伏，以及第二版的平稳衰减。两版增益相同，同频叠加会改变响度。

[实测和缓存结果](../experiments/014-tuning.md) · [写谱](score.md) · [手册首页](../manual.md)
