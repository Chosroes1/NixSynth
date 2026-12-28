# 选区、Nix 草稿和声音计算

这是第二阶段的一组实验。目标是从卷帘选中几次实际演奏，在相同的上下文里读音符、改演奏、改声音，然后再决定保留哪些修改。下文的操作和数据结构都可调整。

## 三分钟试一次

从仓库根目录打开 [Prism](../../experiments/nixscore/examples/prism.nix)。希望只看界面时可加 `--silent`。开始播放前先调低音量。

```sh
python -B experiments/terminal/studio.py --project experiments/nixscore/examples/prism.nix
```

1. 保持在第一个音，执行 `:select siblings`。这段乐句出现了三次，中间一次整体移高五个半音。
2. 执行 `:nix`，输入 `map (n: n.pitch) selection`，按 Ctrl-G。应该得到 62、67、62。Enter 在草稿里换行。
3. 按 Ctrl-L 清空，输入下面的表达式，按 Ctrl-G。预览列出三个目标及其传递曲线的变化。这里的曲线横轴是输入振幅，纵轴是输出振幅。
4. 按小写 `a` 听当前编辑层，`b` 听候选，空格暂停。Enter 确认，Esc 放弃。确认后按 `u` 可一次撤销三个音，`r` 重做。
5. 可执行 `:select all`、`:tool fold` 试一遍全曲。执行 `:select clear` 恢复只处理光标音。用 `:w` 保存新的 JSON 会话，`:q` 退出。

```nix
apply (n: {
  params.curve = lib.transfer 65 (x: x * x * x);
})
```

同一处还可以改乐谱。下面的例子在已有移调基础上加两个半音，并将起音推迟三分之一拍。

```nix
apply (n: {
  pitch = n.pitch + 2;
  at = lib.time.add n.at lib.third;
})
```

## 一次操作如何生效

[草稿求值入口](../../experiments/nixscore/scratch.nix) 提供这些名字。

| 名字 | 内容 |
| --- | --- |
| `selection` | 按生效起音排序，同拍保持原顺序。每项含生效值、ref、inherited、origin、steps、muted、source |
| `selected` | 上述列表的第一项。没有标记时就是光标音 |
| `project` | id、title、bpm、length、tracks、path |
| `lib` | 和编曲时相同的 Nix 库 |
| `tools` | 工程提供的函数集。可用 `builtins.attrNames tools` 查询 |
| `apply` | 给选中音逐一计算局部修改。空属性集表示跳过 |

普通表达式返回 JSON。变换可以提供 pitch、at、duration、velocity、muted、params 中的任意几项。params 按键合并。at 和 duration 接受整数拍或正分母分数。保持绝对音高锁定，其他音高修改转成相对原值的移调。at 转为相对时间偏移。已有目标继续用原来的 exact 或 follow，新目标暂用 follow。

[适配层](../../experiments/nixscore/scratch.py) 按输入顺序绑定每个目标，拒绝增删音符、改身份和跨轨移动。整组通过现有工程验证才能试听和提交。遇到未处理冲突先回到 `:review`。试听定位在首个实际变化的旧、新起点中较早的一个之前四分之一拍，沿用当前静音和独听。预览结束会回到原来的播放位置并停下。试听仍依赖后台离线渲染。

命令行和终端共享变换、验证和会话。以下命令默认只输出 JSON。给变换另加 `--save 新文件.json` 保存整个候选编辑层，已有文件会受保护。可重复给出 `--target`，也可用 `--track bells` 或 `--all`。

```sh
cd experiments/nixscore
python -B workbench.py examples/prism.nix scratch --all --expr 'map (n: n.pitch) selection'
python -B workbench.py examples/sketch.nix scratch --track bells --tool soften
python -B workbench.py examples/prism.nix scratch --target bells/a/water/rise --expr 'apply (n: { pitch = n.pitch + 2; })'
```

`tools.soften = n: { velocity = n.velocity * 0.8; };` 是 [Sketch](../../experiments/nixscore/examples/sketch.nix) 里的一项工程工具。`:tool soften` 和在草稿中运行 `apply tools.soften` 等价。只保存求值后的修改。重开工程不会自动再次执行草稿，也不会把这段函数作为持续跟随的生成规则。需要每次重新生成时都执行的规则，可在外部编辑器里直接写进编曲。

## 从音符回到定义

`lib.located __curPos` 可包住一个音符格、和弦格或整个片段。对具名属性也可用 `builtins.unsafeGetAttrPos`。组合、重复和变换保留提示，更具体的内部位置优先。加载时把位置单独索引，避免换行改动影响音符身份或会话证据。只索引工程入口所在目录内的本地 Nix 文件。

- 在 Sketch 中，和弦所在行对应两个音和三次演奏，反查能得到六个事件。
- 在 [Estuary](../../experiments/nixscore/examples/estuary/song.nix) 中，旋律跳到动机，低音、铺底和分解和弦跳到和声定义，鼓和应答跳到声部生成器。这里的行号说明作者提供的来源，无法证明这一行是唯一依赖。
- `:source` 读附近几行。`:line 9` 反查当前来源文件，`:line voices.nix 15` 可指定相对工程入口目录的文件和行号。没有定位提示的工程仍可用 `:editor` 打开入口。Prism 的音符来自 Sketch，用 `:editor` 跳到共用乐句，用 `:editor entry` 打开 Prism 自己的音色和工具定义。

外部编辑器按 VISUAL、EDITOR、vi 的顺序选用，拆分为参数后直接启动。vi、vim、nvim、nano 和 emacs 会带行号。返回后显式 `:reload` 更新乐谱和来源位置，重跑已有修改的冲突检查。成功重载清空旧撤销记录和选区，失败保留原视图。工具函数在调用时读取磁盘上的定义，编辑后请先重载。

只打开可信的本地工程，运行读过的表达式。草稿的 Nix 进程使用离线、受限求值，禁用导入构建结果，限制到五秒，允许读取实验代码、工程目录和临时输入。大结果仍可能占用大量内存。工程本身按原有可信模式加载。没有内嵌 Shell。

## 同一张图，两种执行方式

[Glass](../../experiments/nixscore/dsp/glass.nix) 把两个频率比为 1 和 2.005 的三角波混合，经过起音、衰减和松键包络后分支。干声直接输出。效果支路经软饱和和一阶低通，再分到 31 ms 和 47 ms 的左右反馈延迟。每个音独立初始化状态，两路共享低通结果。节点按依赖顺序排列，反馈由延迟节点内部处理。

[Prism](../../experiments/nixscore/examples/prism.nix) 把软饱和换成用户编写的 Nix 函数。`lib.transfer` 在 -1 到 1 之间等距采样，点数为 3 至 257 之间的奇数，包含两个端点。要求输出也在该范围内，零输入映射到零。运行时按输入振幅查表并线性插值。已有 [Cycle](../../experiments/nixscore/examples/cycle.nix) 则是按振荡器相位查一个周期。两种表的自变量不同。

[直接求值](../../experiments/nixscore/dsp/reference.nix) 用 Nix 逐样本生成信号，包含延迟反馈和低通的状态递推。[Python 执行器](../../experiments/nixscore/graph.py) 按同一组节点计算数组，负责终端和整曲导出。对照范围是干声、处理后的左声道和右声道。最终干湿混合、声像、力度、末尾淡出和写文件在 Python 中完成。图引擎暂时复用 pick 参数作 Wet 控件，范围为 0.005 到 0.995。

回到仓库根目录复现。脚本为每次运行创建新目录，输出路径和数据报告。

```sh
python -B experiments/nixscore/probe.py
python -B experiments/nixscore/probe.py --prism
experiments/nixscore/verify.sh --assets
```

没有本地 MIDI 时省略 `--assets`。打开生成目录的 `listen.html` 可在两版和差分间切换。`direct.wav` 是直接运行 Nix 后的两个效果输出，做过统一峰值缩放。`dry.json` 或 `fold.json` 可配合对应工程的 `--session` 打开。回读验证采样率、声道、帧数、有限值、峰值和 24 位量化误差。

| 本机单次记录，44.1 kHz | Glass | Prism |
| --- | --- | --- |
| 8,192 帧，440 Hz，三路最大绝对误差 | 0 | 3.33 × 10⁻¹⁶ |
| 30,870 帧，约 293.665 Hz，三路最大绝对误差 | 0 | 3.33 × 10⁻¹⁶ |
| 同一长片段，改用 fold 曲线 | 未运行 | 4.44 × 10⁻¹⁶ |
| 长片段 Nix 进程含 JSON / Python 内存计算 | 196 / 6.5 ms | 218 / 6.4 ms |

计时包含不同的固定开销，不能据此预测实时延迟。整曲两版各 330,750 帧，7.5 秒。Glass 在相同增益下比较 85% 和 0.5% 湿声。Prism 保持 85% 湿声，对比软饱和与三次函数折叠，离线页将整曲 RMS 对齐到约 0.17361。终端的 A/B 仍按各版本的分轨峰值限制增益。RMS 对齐也不能保证感知响度相同。

这轮只检验两套执行方式在所测输入上的一致性。插值会引入近似，非线性处理可能产生混叠，反馈尾音受每个音的 release 限制。更长的跨音状态、过采样和实时调度仍待实验。
