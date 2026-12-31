# NixSynth 示例与曲目署名

## 首选演示

[《欢迎来到月面旅行团》](../../../docs/manual/moon-tour.md)附带第 29–36 小节的[结构化 Nix 乐谱](moon-tour/score.nix)（从 0 编号）。原曲《月面ツアーへようこそ》由 ZUN 创作，MIDI 制作者为 [KR. Palto47](https://www.youtube.com/watch?v=O_ue5kcYJtE)。本演示是东方 Project 非官方二次创作。可直接打开[工程](moon-tour/project.nix)。[曲目说明](moon-tour/README.md)列出谱面来源及使用条件。

## 原创教学与测试曲

以下原创示例曲的乐谱由 **ChatGPT（Codex）** 为 NixSynth 编写。可直接用仓库中的 Nix 文件运行，无需另备 MIDI。

| 曲目 | 工程与用途 |
| --- | --- |
| Brook | [独奏](tutorial/solo.nix)、[三轨](tutorial/arrangement.nix)、[混音](tutorial/mix.nix)，配合写谱与音色教程 |
| First Ferry · 初渡 | [16 小节三轨短曲](handwriting/ferry.nix)。[从空文件到导出](../../../docs/experiments/019-ferry.md)，只改一次演奏，组合局部微调、渐快和渐慢 |
| Footpath | [用 C4、D4 写两小节](handwriting/names.nix)，从普通键盘输入音名，试着[只改一个音](../../../docs/experiments/019-pitches.md) |
| Footpath · Across the turn | [恒速](handwriting/pace.nix)、[两点渐慢](handwriting/points.nix)、[区间渐慢](handwriting/interval.nix)。[比较改谱后的速度和松键时间](../../../docs/experiments/019-time.md) |
| Footpath · After the turn | [拨弦和一次回声](handwriting/sound.nix)。[用同一份谱对比乐器、释放和混音尾音](../../../docs/experiments/019-sound.md) |
| Kite | [逐音命名](handwriting/named.nix)、[省略命名](handwriting/sketch.nix)、[只命名一个音](handwriting/mixed.nix)和[双轨编曲](handwriting/song.nix)。见 [Vim 手写实验](../../../docs/experiments/019-handwriting.md) |
| Kite · Two arcs | [同一乐句演奏两遍](handwriting/anchors.nix)，试验[补名、改名和单次演奏的局部修改](../../../docs/experiments/019-identity.md) |
| Kite · Four colors | [同一乐句的四种调律](handwriting/colors.nix)，对照[标准键、局部微调、纯律和自定义音程](../../../docs/experiments/019-pitches.md#colors) |
| Sketch | [三遍乐句](sketch.nix)，练习局部编辑。[Glass](glass.nix)、[Prism](prism.nix)、[Porcelain](porcelain.nix) 用同一份谱展示不同乐器和效果。[时间实验](../../../docs/experiments/009-timeline.md)延长一个音，比较换拍和变速。可在终端打开[时间轴工程](timeline/project.nix) |
| Sketch · Curves | [速度与自动化工程](timeline/curves.nix)，比较按拍和按秒的速度渐变、控制点和插值，见[实验记录](../../../docs/experiments/013-curves.md) |
| Still Water | [十二平均律](tuning/project.nix)与[纯律](tuning/pure.nix)大三度，末尾与 550 Hz 参考音叠加。见[调律手册](../../../docs/manual/tuning.md) |
| Silver Thread | [逐音曲线工程](tuning/motion.nix)，比较滑音、弯音和颤音，见[终端编辑和 MIDI 近似](../../../docs/manual/pitch.md) |
| After Rain | [完整工程](touch/project.nix)、[对照](touch/plain.nix)、[MIDI 交换版](touch/pedal.nix)，比较[逐音强弱、连奏和延音踏板](../../../docs/manual/expression.md) |
| Night Crossing | [36 小节双轨工程](crossing.nix)，在第 60 秒变速，配合[流式导出](../../../docs/manual/stream.md)检查踏板延音和反馈回声 |
| Paper Fold | [重复两遍的和弦与旋律](fold.nix)，对听[转位和乐句移位](../../../docs/manual/batch.md)，复核改谱后的选区 |
| Group Pulses | [四小节节奏](timeline/groups.nix)，修改 7/8 的分组时重新生成音符，见[时间轴手册](../../../docs/manual/timeline.md) |
| Cut and Count | [节奏工程](timeline/accents.nix)，用弱起、短小节、固定换拍点和嵌套分组生成重音，见[实验记录](../../../docs/experiments/013-meter.md) |
| Estuary | [八轨编排](estuary/song.nix)、[Enamel 版本](estuary/production.nix)、[Swing 原谱与反馈](onset/original.nix)、[Swing 版本](onset/estuary.nix)，用于多轨试听、[起音对照](../../../docs/experiments/008-onset.md)和缓存验证 |
| Swing · Reopen | [两个音的工程](onset/pair.nix)，试验[保持时长、锁定松键与改谱重开](../../../docs/experiments/012-nixscore-plan.md) |
| Lanterns | [双声部练习](piece.nix)，用于早期编辑与拨弦实验 |
| Bent Triangle | [单周期波形](cycle.nix)，用于自定义振荡器 |
| Five to Seven | [脉冲乐句](revision/phrase.nix)，用于检查重新生成后的事件身份 |

[返回首页](../../../README.md) · [用户手册](../../../docs/manual.md)
