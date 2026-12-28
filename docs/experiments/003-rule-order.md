# 3.3 · 手调的 0.5 还要再轻两成吗？

2026-12-27。延续[固定选区](003-velocity-rules.md)和[动态选区](003-family-selection.md)，这次把同一条力度规则放在手工修改的前后，试听两种结果。原会话继续采用先规则、再手调的顺序。

## 先听一次

在项目根目录用 Bash 运行。生成物进入新的 `out/order-…` 目录。用浏览器打开命令输出的 `listen/listen.html`，无需运行终端播放器。

```bash
p=experiments/nixscore
proj=$p/examples/rules/inserted.nix
mkdir -p out
d=$(mktemp -d out/order-XXXXXX)
run_workbench() { python -B "$p/workbench.py" "$proj" "$@"; }
run_workbench edit keys/outro/c/pulses/hit-4 --velocity 0.5 --save "$d/manual.json"
run_workbench --session "$d/manual.json" rule soften --family keys/intro/c/pulses/hit-4 --save "$d/last.json"
run_workbench --session "$d/last.json" order soften manual-first --listen "$d/listen" --save "$d/first.json"
run_workbench --session "$d/first.json" bypass soften --save "$d/bypass.json"
run_workbench --session "$d/first.json" trace keys/outro/c/pulses/hit-4 | jq .velocityPath
```

先调低播放音量，点击播放。页面默认循环尾奏里发生变化的位置。按 1、2 交替听两版，按 3 单独听差分。注意同一声拨弦在前后几声之间是否突出，以及哪一版的重音更符合你的预期。

谱上有三个乐句，生成器给出的力度都是 0.9。每句的第四次触发都挂着同一条规则 `soften`，只有最后一处另有手工力度 0.5。规则把输入乘以 0.8。这里的数值代表演奏力度，不能直接理解为人耳听到的响度比例。

| 版本 | 前两句的第四个音 | 尾奏的第四个音 | 尾奏的计算过程 |
| --- | ---: | ---: | --- |
| A · last.json | 0.72 | 0.5 | 0.9 × 0.8 得到 0.72，再由手工值 0.5 覆盖 |
| B · first.json | 0.72 | 0.4 | 手工值 0.5 先替换 0.9，规则再乘 0.8 |
| 旁通 · bypass.json | 0.9 | 0.5 | 暂时跳过规则，保留手工值 |

A 适合“最后这一下我已经调好了”。B 适合“这组音都轻两成，包括我调过的那个音”。两版共用增益，差分只包含尾奏这个音和它的尾音。

## 在终端里试

接着用上面的 Bash 变量。只加载可信的本地工程。

```sh
python -B experiments/terminal/studio.py --project "$proj" --session "$d/last.json"
```

1. 按 3 查看同源音。初始选中 pre 的第四个音，按两次 `]` 移到 outro。输入 `:why` 看当前音的力度来源，Esc 收起。
2. 输入 `:order soften manual-first`，在预览里用 a、b 从尾奏附近对听。Enter 提交，Esc 放弃。输入 `:why` 应看到 inherited 0.9、manual 0.5、soften 0.4。
3. 按 i 进入编辑，按 Tab 从 Pick 移到 Vel in，按一次 ↑。手调输入变成 0.51，规则输出为 0.408。宽窗口的 Vel out 显示实际输出。按 Esc 取消本次微调。
4. 输入 `:bypass soften`，按 Enter 后手工值仍在。输入 `:enable soften` 并提交恢复规则。按 u 或 r 撤销或重做整组操作，`:w` 另存。执行 `:order soften rule-first` 可切回 A。
5. 要撤掉手工例外，在力度编辑中按 Backspace、Enter。无论采用哪种顺序，启用规则时都恢复为 0.72。旁通后恢复为 0.9。

## 计算和保存

- `order`、`bypass`、`enable` 作用于完整规则组，保留成员、动态查询、逐音证据和手调数值。旁通保留规则绑定，`unrule` 才会解除。旧目标的身份或版本冲突仍需先复核。重叠的两条力度规则继续报错。
- CLI 不加 `--save` 时只预览，`--listen 新目录` 比较当前与候选。没有可听差分时可省略 `--listen`，仍能保存顺序。终端 `:rules` 和 CLI `trace` 使用相同的计算步骤。后者的 `velocityPath` 按执行顺序给出数值。
- 只有 `manual-first` 把手调力度作为函数输入。终端的 Vel in、CLI 的 `edit --velocity`、草稿中的 `n.velocity` 和返回的 `velocity` 都对应这个输入。草稿可以用 `n.effectiveVelocity` 单独查询最终结果。音高、时值和其他手工字段仍各自独立，力度函数看到的其他字段来自继承值。
- [加载器](../../experiments/nixscore/open.nix)继续预计算继承力度对应的结果。遇到新的手调输入，[工程适配器](../../experiments/nixscore/project.py)批量交给相同的 Nix 函数求值，按当前工程、规则、事件和输入复用结果。例外输入会增加一次受限 Nix 求值。工程应能在工程目录和实验库的读取范围内离线求值。
- 新求值会核对可见工程快照。若谱面、版本或预计算结果变化，先 `:reload`。快照无法证明任意函数等价，尤其是改动只影响特定手调输入时。作者仍需在改变函数语义时递增版本。会话只保存数据，使用非默认顺序或旁通时标记为实验格式 `nixscore-rules-3`，恢复默认设置后可以沿用旧格式。

验证包括[规则计算与文件回读](../../experiments/nixscore/tests/test_order.py)和[终端操作](../../experiments/terminal/test_project_ui.py)。测试同时使用平方函数验证非线性规则，检查零力度、越界、动态新增成员、重复重载、撤销和路径冲突。

运行 `experiments/nixscore/verify.sh --assets` 通过 102 项 Nix 断言、74 项工程测试、22 项终端测试、Node 试听页模拟和 56,108 条本地 MIDI 消息核查。A/B 复用 15 个音中的 14 个，与独立完整渲染逐样本一致。回读的 24 位差分 WAV 与 B 减 A 相差不超过一个量化单位，目标发声范围外为零。按文档复跑生成的四份会话和三个 WAV 与首次结果逐字节一致。另用 Node 检查新页面的切换、循环、定位和内嵌文件，未向声卡输出。
