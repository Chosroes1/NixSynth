# 音色与混音

[用户手册](../manual.md) · [乐器与参数](#pluck) · [单周期波形](#wave) · [单音信号图](#graph) · [混音与自动化](#bus) · [验证与排错](#check)

乐器为每个音符分别生成声音。音符先在轨道内相加，再由工程的混音图处理轨道和总线。单音效果随每次起音重新初始化，共享效果可以延续到后续音符。

<a id="start"></a>
<a id="pluck"></a>
## 1. 乐器与参数

在 `lib.project` 的轨道上设置 `instrument = lib.instrument 引擎名 参数集;`。下面的表达式可以替换[最小工程](../manual.md#first-score)中 `instrument` 的值。

```nix
lib.instrument "pluck" {
  pick = 0.22;
  harmonics = 18;
  attack = 0.002;
  decay = 0.55;
  release = 0.36;
  pan = 0;
}
```

`lib.project` 提供 `pick = 0.24`、`pan = 0`、`decay = 0.3` 三个默认值。轨道乐器覆盖默认值，音符的 `params` 再覆盖同名字段。`trace` 返回的 `effective.params` 给出合并结果。

| 参数 | 范围 | 作用 |
| --- | --- | --- |
| `pick` | 大于 0 且小于 1 | 随引擎控制拨弦位置、瞬态、谐波权重或干湿比 |
| `harmonics` | 整数 1–80 | 拨弦和簧片的分音数上限，默认 40 |
| `attack` | 0–2 秒 | 起音时间，值越大起音越缓，默认 0.00085 秒 |
| `decay` | 0.001–60 秒 | 按键期间的衰减时间尺度 |
| `release` | 0.01–4 秒 | 进入释放段后预留的合成时间，默认 0.3 秒 |
| `pan` | −1 至 1 | −1 为左，0 为居中，1 为右 |

`gate` 和 `duration` 使用拍数，`attack`、`decay` 和 `release` 使用秒。100 BPM 时半拍为 0.3 秒，改变速度会改变按键时间，释放时间保持原值。普通音从松键开始释放。[延音踏板](expression.md)可将释放推迟到抬起踏板时。

在 `pluck`、`reed`、`kick`、`snare`、`hat`、`table` 中，省略 `release` 和显式写 `release = 0.3;` 使用同一条释放包络。为保留原先省略参数时的声音，0.3 秒使用原有的 0.038 秒衰减时间常数，其他值仍取释放时长的八分之一。旧工程若曾显式写 0.3，重新渲染的波形可能略有变化。`graph` 沿用自己的包络并要求显式提供 `attack` 和 `release`。

要确认释放和总线延迟各自增加了多少帧，可用 [`timings --summary`](timeline.md#output-length)。[换音色实验](../experiments/019-sound.md)给出了固定增益下的逐项对照。

### 内置引擎

| 引擎 | 合成方法 | 参数示例 |
| --- | --- | --- |
| `pluck` | 叠加衰减分音和短促的触弦噪声，高次分音衰减较快 | `{ pick = 0.22; harmonics = 18; }` |
| `reed` | 在相同的分音模型中减弱偶次分音 | `{ harmonics = 7; attack = 0.08; decay = 2.0; }` |
| `kick` | 音高快速下滑的振荡器叠加短噪声 | `{ pick = 0.15; decay = 0.09; }` |
| `snare` | 衰减振荡器叠加噪声，`pick` 控制噪声量 | `{ pick = 0.4; decay = 0.07; }` |
| `hat` | 高频噪声叠加振荡器，`pick` 控制振荡成分 | `{ pick = 0.12; decay = 0.035; }` |

拨弦模型中，第 n 个分音的权重含有 `sin(π × n × pick)`。当 `pick = 0.5` 时，偶次分音的该项接近零。上述五种引擎和 `table` 使用单音的均方根电平调整增益。计算时包含释放段，排除踏板延长的部分。因此按键时长或释放时长都可能影响起音电平。可用[单音增益实验](../experiments/019-gain.md)试听三种算法。实验没有改变工程的默认增益算法。

### 单音参数

在 `lib.line` 中，可将音高替换成含 `pitch` 的属性集。下式只覆盖该音的力度、拨弦位置和声像。乐句被重复引用时，所有实例都继承这些值。仅调整某一次演奏可使用[编辑会话](../manual.md#export)。

```nix
lib.note "tone" {
  pitch = 60;
  velocity = 0.55;
  params = { pick = 0.5; pan = -0.55; };
} 1
```

<a id="wave"></a>
## 2. 单周期波形

`table` 引擎接收 `cycle` 数组。定义从相位到振幅的函数，按等间隔采样一个周期。相位从 0 开始，不重复存储相位 1 的端点。数组长度为 8–256，振幅必须在 −1 至 1 之间，所有点不能完全相同。

以下乐器使用 64 个采样点表示三角波。`peak` 在 0 与 1 之间，指定到达峰值的相位。取 0.5 时波形对称，偶次谐波减弱。

```nix
let
  peak = 0.25;
  shape = phase:
    if phase < peak then -1.0 + 2.0 * phase / peak
    else 1.0 - 2.0 * (phase - peak) / (1.0 - peak);
  cycle = builtins.genList (i: shape (i / 64.0)) 64;
in lib.instrument "table" { inherit cycle; decay = 0.7; }
```

`64.0` 使 Nix 执行浮点除法。引擎对波形做傅里叶分解，按音高重建，跳过直流和达到采样率一半的分量。`pick` 调整高次分量的权重。其他周期函数使用同一接口，例如方波可写作 `phase: if phase < 0.5 then 1.0 else -1.0`。

<a id="graph"></a>
## 3. 单音信号图

`graph` 引擎用 `graph.nodes` 声明处理顺序，用 `graph.outputs` 指定干声、左路处理信号和右路处理信号。节点数量为 1–32，每个 `id` 唯一，只能引用排在前面的节点。乐器需显式提供 `attack` 和 `release`。

下面的乐器将两个三角波混合，施加包络，再经过饱和、平滑和左右延迟。`dry` 同时保留一条直达输出。

```nix
lib.instrument "graph" {
  attack = 0.006;
  decay = 0.22;
  release = 0.45;
  pick = 0.72;
  graph = {
    nodes = [
      { id = "base"; op = "triangle"; ratio = 1.0; }
      { id = "upper"; op = "triangle"; ratio = 2.005; }
      { id = "tone"; op = "mix"; a = "base"; b = "upper"; amount = 0.22; }
      { id = "dry"; op = "envelope"; input = "tone"; }
      { id = "edge"; op = "drive"; input = "dry"; gain = 2.4; }
      { id = "body"; op = "smooth"; input = "edge"; alpha = 0.14; }
      { id = "left"; op = "echo"; input = "body"; seconds = 0.031; feedback = 0.32; }
      { id = "right"; op = "echo"; input = "body"; seconds = 0.047; feedback = 0.32; }
    ];
    outputs = [ "dry" "left" "right" ];
  };
}
```

| 算子 | 输入与控制 |
| --- | --- |
| `triangle` | `ratio` 为振荡器频率与音符基频之比，2 表示高八度 |
| `mix` | 输入 `a` 和 `b`，`amount` 为 `b` 的权重，范围 0–1 |
| `envelope` | 使用乐器的起音、衰减和释放参数。在释放时间的前半段线性降到零 |
| `drive` | `gain` 控制进入饱和曲线前的增益 |
| `smooth` | 一阶平滑，`alpha` 越小，平滑越强 |
| `echo` | `seconds` 为延迟秒数，`feedback` 为反馈系数。输出包含输入信号 |
| `curve` | 使用乐器提供的振幅映射表 |

`pick` 在此控制处理信号的权重。取 0.72 时，每个声道混入 28% 的干声和 72% 的对应处理信号。单音回声只计算到释放时间结束。

### 自定义振幅曲线

`lib.transfer 点数 函数` 在 −1 至 1 上采样振幅映射，点数为 3–257 的奇数。输出范围为 −1 至 1，输入 0 时必须输出 0。执行器在相邻点之间做线性插值。

将处理节点设为 `{ id = "edge"; op = "curve"; input = "dry"; }` 后，在乐器参数中添加以下字段，与 `graph` 同级。单件乐器内的 `curve` 节点共用这张表。

```nix
curve = lib.transfer 65 (x: 1.5 * x - 0.5 * x * x * x);
```

<a id="bus"></a>
## 4. 总线与自动化

在 `lib.project` 中添加 `mix` 函数，与 `tracks` 同级。函数接收轨道引用、采样率、速度及[混音算子](../../experiments/nixscore/dsp/routes.nix)，返回命名节点 `nodes` 和总输出 `output`。

| 表达式 | 作用 |
| --- | --- |
| `tracks.main` | 引用名为 `main` 的轨道，对应命令行中的 `@main` |
| `sum [ 输入 … ]` | 将多个信号相加 |
| `gain 倍率 输入` | 调整音量，倍率可为常数或自动化曲线 |
| `drive 强度 输入` | 饱和处理，强度可随时间变化 |
| `delay 帧数 输入` | 只输出延迟信号，与原信号相加可产生回声 |

命名节点以字符串引用，按依赖顺序求值。混音图最多 64 个节点，节点之间不能循环引用。每条路径累计预留的延迟尾音最多 4 秒。

下列字段适用于包含 `main` 轨的工程。直达声和延迟返回分别进入 `master`。多轨工程需将其他轨道也接入输出路径。

```nix
mix = { tracks, rate, bpm, sum, gain, delay, ... }:
  let
    frames = builtins.floor (rate * 30.0 / bpm + 0.5);
    point = at: value: { at = lib.time.normalize at; inherit value; };
    level = {
      mode = "linear";
      points = [ (point 0 0.05) (point 4 0.4) (point 8 0.1) ];
    };
  in {
    nodes = {
      tap = delay frames tracks.main;
      wet = gain level "tap";
      master = sum [ tracks.main "wet" ];
    };
    output = "master";
  };
```

延迟帧数按 `采样率 × 60 × 拍数 / BPM` 四舍五入。100 BPM、44,100 Hz 下，半拍为 13,230 帧。[变速工程](timeline.md)传给混音函数的 `bpm` 是起始速度。按此数值计算的固定延迟在后续变速时保持原帧数。默认按完整速度表换算各控制点。控制点换算到采样帧后须严格递增。`linear` 在相邻点之间线性插值，`hold` 保持前值直到下一点。上例先延迟再调整增益，倍率由回声实际出现的拍位决定。

### 可选实验 · 按拍或按秒控制

`gain` 和 `drive` 的曲线可独立选择两个时间域。以下曲线在工程开始和第 3 秒各有一个控制点，中间按走过的拍数调节倍率。减速时每秒变化较少，加速时每秒变化较多。

```nix
{
  mode = "linear";
  anchor = "seconds";
  interpolate = "q";
  points = [ (point 0 1) (point 3 1.4) ];
}
```

沿用上例的 `point`。曲线的 `anchor` 指定位置单位，默认 `"q"` 跟随音乐位置，`"seconds"` 固定在工程开始后的秒数。单个点可用 `((point 4 1) // { anchor = "q"; })` 覆盖。改速后若两点重合或逆序，工程检查会报错。

`interpolate` 只影响线性插值，默认 `"seconds"` 沿用按帧插值，`"q"` 按实际控制帧间的拍数插值。`hold` 仍在控制帧切换。见[渐变与控制点实验](../experiments/013-curves.md)。

<a id="check"></a>
## 5. 验证与排错

`inspect` 的 `mix` 字段列出总线、执行顺序、未接入输出的节点和尾音帧数。使用[导出命令](../manual.md#mix)的 `--bus` 参数，可以分别导出活动轨道和总线。普通工程直接导出 WAV 时按峰值缩放到 0.85，带混音图的工程采用固定输入增益。比较音色时应控制响度差异。

| 现象 | 检查项 |
| --- | --- |
| 参数只影响部分音符 | `trace` 中的 `effective.params`，检查音符是否覆盖轨道参数 |
| `Invalid … parameter set` | 检查引擎与参数是否匹配。切换乐器时移除旧引擎专用字段 |
| `Missing or forward input` | 单音图的节点顺序、输入名称及唯一标识 |
| 节点没有改变声音 | 检查单音图的三路输出和混音图的 `mix.unused` |
| 回声截断 | 单音图的 `release` 或总线延迟的尾音预算 |
| 总线削波 | 降低进入求和节点的信号增益，播放器音量不影响导出文件 |

[Brook 示例工程](../../experiments/nixscore/examples/tutorial/)包含拨弦、波表、单音信号图和多轨混音的完整定义。该原创教学曲由 ChatGPT（Codex）编写。

[单音图算子](../../experiments/nixscore/graph.py) · [混音图算子](../../experiments/nixscore/mixgraph.py) · [声音引擎](../../experiments/nixscore/pluck.py)
