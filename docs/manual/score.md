# Nix 乐谱

[用户手册](../manual.md) · [音符与和弦](#phrase) · [时间](#time) · [节奏](#rhythm) · [多轨编排](#tracks) · [变换](#variation) · [局部编辑](#edit) · [音色与混音](sound.md)

乐谱由片段组成。每个片段有独立的长度和一组事件。事件名标识音符，放置路径标识它在编排中的位置。同一片段可以被多个轨道或多个位置引用。

<a id="start"></a>
## 1. 工程与函数库

工程入口通常写成 `{ lib }: lib.project { … }`。加载器传入[作曲函数库](../../experiments/nixscore/compose.nix)，其中包含[基础乐谱函数](../../experiments/nixscore/score.nix)和[有理数时间运算](../../experiments/nixscore/time.nix)。完整入口见[工程结构](../manual.md#first-score)。

| Nix 写法 | 含义 |
| --- | --- |
| `let … in …` | 在 `let` 中命名乐句、参数和函数，在 `in` 后返回结果 |
| `inherit (lib) note rest;` | 在当前作用域引入 `lib.note` 和 `lib.rest` |
| `[ (note …) (rest …) ]` | 列表元素用空格分隔，括号把一次函数调用组成一个元素 |
| `cell // { velocity = 0.62; }` | 返回更新后的属性集。右侧同名字段覆盖左侧，嵌套属性集整项替换 |
| `import ./phrase.nix { inherit lib; }` | 读取相对路径下的乐句函数并传入 `lib` |

<a id="phrase"></a>
## 2. 音符、休止与和弦

`lib.line 名称 步骤列表` 从第 0 拍开始逐步推进。每一步占用 `span` 拍，可以包含零个、一个或多个音符。事件名在同一乐句内必须唯一。

如果想先把旋律写下来再给个别音命名，可试用 [Kite 手写实验](../experiments/019-handwriting.md)。简写由示例内的 `write.nix` 提供，下面的 `lib.note` 仍须写事件名。

| 表达式 | 结果 |
| --- | --- |
| `lib.note "a" 60 1` | 名为 `a` 的 C4，占一拍 |
| `lib.rest lib.eighth` | 休止半拍 |
| `lib.chord { low = 60; high = 67; } 2` | 两个音同时开始，整步占两拍 |
| `lib.located __curPos cell` | 为这一步附加源码位置，供终端 `:source` 使用 |

音高可写成 `lib.pitches` 中的音名或 MIDI 编号。`C4` 为 60，`A4` 为 69。用 `with lib.pitches;` 让后面的表达式直接使用音名。

```nix
tracks.lead.score = with lib.pitches; lib.line "walk" [
  (lib.note "first" C4 1) (lib.note "next" D4 1)
];
```

升音使用 `s`，例如 `Cs4`。十二平均律中若想写降 D，可在 `let` 内定义 `Db4 = lib.pitches.Cs4;`。两个名字求值后都是 61，拼写只保留在源文件里。参见[键盘输入与局部简写](../experiments/019-pitches.md)。

终端与命令行支持小数半音、[`lib.tuning` 调律表达式](tuning.md)和[逐音曲线](pitch.md)。默认 MIDI 导出要求音高可精确表示为 0–127 的整数键。

单音和和弦成员都可以用属性集指定 `pitch`、`duration`、`velocity` 和 `params`。力度范围为 0–1，优先使用单音值，其次用整步值，默认 0.7。以下表达式可直接赋给轨道的 `score`。

```nix
lib.line "phrase" [
  (lib.note "start" 60 lib.third)
  (lib.note "middle" 64 lib.third)
  (lib.note "end" 67 lib.third)
  ((lib.chord {
    low = 60;
    high = { pitch = 67; duration = lib.eighth; velocity = 0.46; };
  } 2) // { gate = 1; velocity = 0.62; })
  (lib.rest 1)
]
```

三个三连音占第一拍。和弦从第 1 拍起，高音在第 3/2 拍松键，低音在第 2 拍松键，休止从第 3 拍开始。整句共四拍。

<a id="time"></a>
## 3. 时间与松键

四分音符为一拍。乐谱以整数或有理数表示拍位，渲染时才把起音和松键位置换算成采样帧。

| 时值 | 拍数 | 写法 |
| --- | ---: | --- |
| 全音符、二分音符、四分音符 | 4、2、1 | `lib.whole`、`lib.half`、`lib.quarter` |
| 八分音符、十六分音符 | 1/2、1/4 | `lib.eighth`、`lib.sixteenth` |
| 八分三连音 | 1/3 | `lib.third` |
| 附点四分音符 | 3/2 | `lib.time.fraction 3 2` |
| 一拍五等分 | 1/5 | `lib.time.fraction 1 5` |

`lib.time` 提供 `add`、`subtract`、`multiply`、`less` 等运算。例如 `lib.time.multiply lib.third lib.eighth` 得到 1/6 拍。Nix 的整数除法 `1 / 3` 会得到 0，因此分数拍需用 `fraction`。

- **步长**　`span` 决定下一步从哪里开始。和弦只推进一次，休止只推进时间。
- **谱面时长**　优先使用单音的 `duration`，其次是整步的 `gate`，最后使用 `span`。谱面终点等于起音加谱面时长。默认在此松键。[按键比例和连奏](expression.md)会影响实际松键拍位。
- **声音尾部**　乐器的 `release` 以秒计，混音效果还可以延长声音。两者都不改变下一步的起点。

<a id="rhythm"></a>
## 4. 指定拍位与生成节奏

`lib.pattern 名称 { length = …; events = …; }` 直接指定片段长度和各音的相对起点。`at` 必须非负，`duration` 必须为正。事件在属性集中的书写顺序不决定起音顺序。

```nix
lib.pattern "bass" {
  length = 4;
  events = {
    root = { at = 0; pitch = 38; duration = 1; velocity = 0.64; };
    fifth = { at = 2; pitch = 45; duration = lib.eighth; velocity = 0.48; };
  };
}
```

等分节奏可用 `lib.rhythm` 指定格子，或用 `lib.pulses` 按触发次数生成。下面两种表达式均可作为轨道的 `score`。

```nix
lib.rhythm "grid" { text = "X...x...X...o..."; pitch = 78; span = 4; rule = "slot"; }
```

```nix
lib.pulses "hits" { slots = 16; count = 5; pitch = 78; rule = "ordinal"; }
```

`rhythm` 每个字符占一格，`.` 休止，`X`、`x`、`o` 的力度分别为 0.94、0.7、0.42。`pulses` 将触发位置向下取整到格子，上例选中第 0、3、6、9、12 格。两者默认跨度为四拍，未指定 `gate` 时每音按住半格。

`rule` 决定修改随什么位置变化。`"slot"` 使用从 0 开始的格号，`"ordinal"` 使用从 1 开始的触发序号，`"beat"` 使用精确拍位。改变格数或触发密度后，这三种标识可能指向不同音符。

<a id="tracks"></a>
## 5. 多轨与重复

`lib.place 名称 片段` 给一次放置命名。同级位置名称必须唯一。`lib.sequence` 顺次放置，跨度相加。`lib.par` 同时放置，跨度取最大值。`lib.project` 将各轨并行组合。

下列工程中，`phrase` 是共享乐句。主轨重复两次，低音轨与主轨同时开始。`lib.occurrence` 为每次演奏附加标记，用于结构变化后查找原目标。

```nix
{ lib }:
let
  phrase = lib.line "phrase" [ (lib.note "tone" 60 1) (lib.rest 1) ];
  play = key: part: lib.place key (lib.occurrence key part);
in lib.project {
  id = "two-tracks";
  title = "Two Tracks";
  bpm = 100;
  tracks.main.score = lib.sequence [
    (play "a" phrase)
    (play "b" (lib.transpose 5 phrase))
  ];
  tracks.bass.score = lib.line "bass" [ (lib.note "root" 36 4) ];
}
```

<a id="variation"></a>
## 6. 变换与变奏

变换函数返回新片段，原片段仍可复用。以下表达式中的 `phrase` 代表任意已定义的片段。

| 表达式 | 作用 |
| --- | --- |
| `lib.repeatNamed [ "a" "b" ] phrase` | 按给定名称重复两次 |
| `lib.transpose (-12) phrase` | 所有音符降低一个八度 |
| `lib.stretch lib.eighth phrase` | 起音、时值和片段长度均减半 |
| `lib.mapNotes "short" (n: n // { duration = lib.time.multiply n.duration lib.eighth; }) phrase` | 缩短谱面时长，保留起音和片段跨度 |

`lib.mapNotes 标签 函数 片段` 逐音调用函数，标签写入变换记录。函数可按音高、拍位或其他字段选择目标。下式将高音区的力度乘以 0.6，未显式指定力度的音使用默认值。

```nix
lib.mapNotes "lighter" (n:
  if n.pitch >= 72 then n // { velocity = (n.velocity or 0.7) * 0.6; }
  else n
) phrase
```

移动起音时，若只改 `at`，谱面终点会一起移动。若要保留谱面终点，起音推迟多少就要从 `duration` 中扣除多少，并保证结果仍为正。可用[起音规则实验](../experiments/008-onset.md)在整谱选区上比较这两种操作，查看每一步的起止拍位。

<a id="edit"></a>
## 7. 局部编辑与来源

音符地址由放置路径、片段名和事件名组成。第 5 节工程中的 `main/b/phrase/tone` 指向主轨第二次演奏的音符。以 `inspect` 返回的 `target` 为准，特殊字符会被编码。

| 修改范围 | 方法 |
| --- | --- |
| 所有引用 | 改共享片段的定义 |
| 某一段变奏 | 在放置前应用变换函数 |
| 单次演奏中的一个音 | 在[编辑会话](../manual.md#export)中按地址修改 |
| 随原谱重算的选区 | 绑定[力度规则](../manual.md#rules) |

`trace` 可查询事件来源及生效值。使用 `follow` 时按生成关系匹配目标，`exact` 还要求原路径和继承值保持一致。目标失效或有歧义时，按[冲突处理](../manual.md#help)复核。

要试验先写旋律、再给个别音补名，可以用 [Kite 的音符身份实验](../experiments/019-identity.md)。其中只有第二次演奏的高音被调轻，改名后需要确认修改的新目标。示例提供独立的 `line` 函数，原生工程的跟随和声音规则保持不变。

完整工程见 [Brook 的乐句](../../experiments/nixscore/examples/tutorial/motif.nix)和[多轨编排](../../experiments/nixscore/examples/tutorial/arrangement.nix)。该原创教学曲由 ChatGPT（Codex）编写。
