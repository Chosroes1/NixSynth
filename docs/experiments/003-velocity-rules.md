# 3.1 · 让原来的两处继续轻两成

2026-12-27。[第三阶段计划](003-nixscore-plan.md)的首个实验。工程和会话都可以表达“让前奏和尾奏的第四次触发轻两成”。两者在插入新乐句后发出的声音逐样本一致。移动原演奏时，两种写法会有不同的复核行为。

## 在终端试一次

从项目根目录打开[旧谱](../../experiments/nixscore/examples/rules/old.nix)。只加载可信的本地工程。可加 `--silent` 使用空音频输出。

```sh
python -B experiments/terminal/studio.py --project experiments/nixscore/examples/rules/old.nix
```

1. 按三次 →，当前地址末尾为 `hit-4`。执行 `:select siblings`，选中 intro 和 outro 两处。
2. 执行 `:rule soften`。按 a、b 比较原版与候选，Enter 提交整组，Esc 取消。按 u 撤销，r 重做。
3. 用 `:rules` 检查成员和力度。Esc 收起，`:w` 另存到 `out/sessions/`。下方命令可以直接生成同一份会话。
4. 配合 [inserted.nix](../../experiments/nixscore/examples/rules/inserted.nix) 重开。按 3 查看三个同源音。按 i、Tab 选到 Velocity，调低后按 Enter。用 `:rules` 查看继承值、规则值和手工值。再次编辑力度时按 Backspace、Enter 恢复规则值。
5. 用 `:unrule soften` 解除整组。已有手工修改仍在，按 u 可撤销解除。若要连同手工修改一起删掉某个成员的记录，用 `:drop N`，编号见 `:rules`。

## 从命令行复跑

以下 Bash 命令各次使用独立目录。第一份会话保存逐音结果，第二份绑定固定成员，第三份给尾奏添加例外。输出目录里还有对比原谱与规则版的离线试听页。

```bash
p=experiments/nixscore
r=$p/examples/rules
mkdir -p out
d=$(mktemp -d out/rule-demo-XXXXXX)
run_workbench() { python -B "$p/workbench.py" "$@"; }
pair=(--target keys/intro/c/pulses/hit-4 --target keys/outro/c/pulses/hit-4)
run_workbench "$r/old.nix" scratch --tool soften "${pair[@]}" --save "$d/fixed.json"
run_workbench "$r/old.nix" rule soften "${pair[@]}" --save "$d/pair.json"
run_workbench "$r/inserted.nix" --session "$d/pair.json" edit keys/outro/c/pulses/hit-4 \
  --velocity 0.5 --save "$d/exception.json"
for session in fixed pair exception; do
  run_workbench "$r/inserted.nix" --session "$d/$session.json" inspect |
    jq '[.events[] | select(.target | endswith("/hit-4")) | .velocity]'
done
run_workbench "$r/inserted.nix" --session "$d/pair.json" listen "$d/inserted"
run_workbench "$r/inserted.nix" --session "$d/exception.json" trace keys/outro/c/pulses/hit-4
```

在同一终端中运行下列命令打开手工例外。

```sh
python -B experiments/terminal/studio.py --project "$r/inserted.nix" --session "$d/exception.json"
```

| 第四次触发的力度 | 新增 pre | 原 intro | 原 outro |
| --- | ---: | ---: | ---: |
| fixed.json | 0.9 | 0.64 | 0.64 |
| pair.json | 0.9 | 0.72 | 0.72 |
| exception.json | 0.9 | 0.72 | 0.5 |
| [source.nix](../../experiments/nixscore/examples/rules/source.nix)，无需会话 | 0.9 | 0.72 | 0.72 |

表中数值经过四舍五入。`rule` 也接受 `--track` 或 `--all`。它们只在创建规则时决定选区。省略 `--save` 只预览。用 `edit 目标 --reset-velocity --save 新文件` 去掉手工力度，或用 `unrule soften --save 新文件` 解除整组。

## 两种写法如何选择

[共享示例](../../experiments/nixscore/examples/rules/phrase.nix)提供同一个函数。工程内写法用 Nix 选择 `first`、`last` 两次演奏的第四次触发，检查各自唯一，再调用 `lib.mapNotes`。想让变换属于编曲、跟随实例跨段移动时，这种写法很直接。保存和修改都在源码里完成。

会话写法将函数留在工程，把“选中了哪些音”交给终端或 CLI。下面的定义也可用于自己的工程。

```nix
let soften = n: n.velocity * 0.8;
in {
  tools.soften = n: { velocity = soften n; };
  velocityRules.soften = { version = 1; apply = soften; };
}
```

`tools` 接收当前生效值，执行一次后保存逐音修改。`velocityRules` 接收经过工程组合的继承值，返回 0 到 1 的数字。一个音先使用规则值，再应用手工力度例外。设置为 0 也有效。多个规则可用于互不相交的选区，每个名字在同一会话中只绑定一组。已有同名组时先解除再重选。

带规则的实验会话标记为 `nixscore-rules-1`。每个成员沿用原有 `basis`、`mode` 和 `edit.ref`，另有 `"transform": {"name": "soften", "version": 1}`。手工例外存在 `edit.set.velocity`。会话中没有可执行表达式。没有规则的会话继续使用 `nixscore-review-1`，旧记录不会被推断成规则。

## 冲突如何复核

将同一份会话配合 [reused.nix](../../experiments/nixscore/examples/rules/reused.nix) 打开。

```sh
python -B experiments/terminal/studio.py --project "$r/reused.nix" --session "$d/pair.json"
```

intro 被替代，原演奏移到 bridge。`:candidate 1 1` 定位，`:retarget 1` 接受。修复前同组的 outro 也暂停计算。终端与 CLI 都阻止播放或导出含冲突的版本。规则按名称整组暂停，独立的手工值仍可检查。

- `follow` 复用生成器的身份依据，`exact` 要求完整快照相同。用 `:rule soften exact` 或 `rule soften --mode exact` 做对照。已有逐音记录继续使用原绑定方式。
- CLI 的 `review` 列出成员、候选、版本和状态。`missing-velocity-rule` 表示工程不再提供此名称，`changed-velocity-rule` 表示版本变化。核对源码后可解除旧组再绑定新定义。
- `invalid-rule-velocity` 表示选中音计算失败、返回类型错误或超出范围。修复函数后重载。Nix 语法错误等未被 `tryEval` 捕获的错误会导致加载失败，终端保留之前的视图。

## 验证和限制

[工程加载](../../experiments/nixscore/open.nix)时对所有音预计算每条规则，和乐谱一起形成快照。`:reload` 才会替换快照。代价随音符数和规则数的乘积增长。作者需要在改变函数语义时主动递增版本，沿用旧版本号的变化无法可靠识别。倍率暂写在 Nix 函数里。动态选区、会话传参和多条规则的计算顺序仍待探索。

[规则测试](../../experiments/nixscore/tests/test_rules.py)和[终端测试](../../experiments/terminal/test_project_ui.py)随 `experiments/nixscore/verify.sh` 自动执行。插入后的对照共 15 个音，13 个可复用。用同一增益回读 44.1 kHz 双声道 24 位 WAV，差分只出现在目标音及其尾音内，误差不超过一个量化单位。测试同时核对独立全量渲染、重开、连续重载、冲突、手工例外和撤销。

2026-12-27 运行 `experiments/nixscore/verify.sh --assets`，通过 102 项 Nix 断言、60 项工程测试、20 项终端测试、Node 离线页模拟和三份本地 MIDI 的 56,108 条消息核查。另用上面的命令重新生成两音试听页，并用 `node experiments/nixscore/tests/listen.cjs "$d/inserted" '2 个音' velocity` 检查内嵌音频、循环、切换和定位。

播放继续借用现有测试工具。规则计算、离线试听页和 WAV 回读均可独立运行。未向声卡输出。
