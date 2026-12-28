# 03 · 改完生成器，哪些音还要轻两成？

2026-12-27，第三阶段讨论稿。起步实验使用已有实现。下文的新增功能、操作顺序和默认行为均为提议。

进展见 [3.1 · 固定选区的力度规则](003-velocity-rules.md)、[3.2 · 动态选区与新成员试听](003-family-selection.md)、[3.3 · 规则顺序与旁通](003-rule-order.md)和 [3.4 · 增量试听](003-incremental-preview.md)。mpv 仅作临时试听工具，播放器选型另行讨论。

## 想完成的一次创作

选中前奏和尾奏里各自的第四次触发，让它们轻两成。后来把整句弹得更重，又在开头插入一遍。重开后，想让原来的两处继续轻两成，听听新插入的那遍要不要跟着变。最后，单独把尾奏那一下固定在 0.5。再次改谱，仍能解释这三个音为什么有不同的力度。

[第一阶段](001-nixscore.md)验证了只改一次演奏仍能保留原型。[第二阶段](002-nixscore.md)能复核旧引用、修复冲突，[草稿区](002-console-dsp.md)还能批量应用 Nix 函数。现在的缺口在保存时出现。以力度为例，会话记住了每个音算出的值，丢失了它们曾属于同一次选择、共同乘过一个系数的信息。

## 起步实验 · 已验证

复用[两版节奏](../../experiments/nixscore/examples/revision/phrase.nix)，按触发次序识别音符。旧谱两处力度均为 0.8，执行一次 `velocity * 0.8` 后保存。新版保持每句 16 格、5 次触发，将力度改为 0.9，并在开头插入一遍。表中数值取到小数点后三位。

| 新谱上的操作 | 新增 pre | 原 intro | 原 outro |
| --- | ---: | ---: | ---: |
| 不加编辑 | 0.9 | 0.9 | 0.9 |
| 重开现有会话，保留逐音结果 | 0.9 | 0.64 | 0.64 |
| 从新谱出发，只对原两处重算 | 0.9 | 0.72 | 0.72 |
| 从新谱出发，重新选每句第四次触发再重算 | 0.72 | 0.72 | 0.72 |
| 在已加载旧结果的两处再执行一次工具 | 0.9 | 0.512 | 0.512 |

两种重算目前都靠手动选择并执行。最后一行是两次连续编辑的合理结果。若用这种办法实现自动重载，每次打开都可能更轻。**同一份源谱和同一组规则重复求值，结果应保持一致。**

另拿[复用路径的新版](../../experiments/nixscore/examples/revision/new.nix)重开旧会话，intro 报 `reused-path`，候选位于 bridge，outro 仍匹配。若直接重新查询全谱的第四次触发，替代者和移走的原演奏都会入选。这两种意图需要分别展示。

在同一份插入后的谱上，用 [render_pair 与 compare](../../experiments/nixscore/pluck.py) 做了两组对照。每组使用公共增益、固定种子和 44.1 kHz 双声道 24 位 WAV。复用渲染与独立全量渲染逐样本一致，回读差分误差在一个量化单位内，目标音及其尾音范围外为零。

| 对照 | 差分落在哪些音 | 复用音符 |
| --- | --- | ---: |
| 保留逐音结果 → 原两处重算 | intro、outro 各自的第四次触发 | 13 / 15 |
| 原两处重算 → 三处重算 | 只有 pre 的第四次触发 | 14 / 15 |

## 建议的实现顺序

### 1. 先让原选区的力度能随谱重算

- 以现有 `scratch` 保存逐音结果作为对照。在实验工程里显式声明具名 Nix 函数，首例只做力度乘法。让用户可以选择保留结果或持续使用这条规则。保留旧会话的读取和行为，不从 0.64 猜回 80%。
- 保存一组结构化引用及选择时的证据，复用 [review.nix](../../experiments/nixscore/review.nix) 的逐音检查。`follow` 和 `exact` 只管原目标能否继续匹配。对继承力度变化，前者在本例可重算，后者仍应报告快照变化。
- 先在独立实验里比较两种维护方式。第一种把选区和变换都写进可信 Nix 工程，第二种由会话记录选区、工程中具名规则的名称和数据参数。只给第二种增加必要的实验数据，不把可执行草稿、导入路径或任意命令写进会话。比较新增一次规则要改几个地方、重开能否复现、函数改名或改定义时能否解释变化。
- 验收时连续重载两次，再保存重开。原两处始终为 0.72，新增一处仍为 0.9。测试组中有一个目标丢失、移动、被替换、重名或数值越界的情况。逐项给出原因和候选，整组未通过时禁止提交、试听和导出该候选。

### 2. 再让用户决定新演奏是否加入

- 比较固定成员和按条件重选。先试“这一轨里同一原型的同名事件”。当前终端的 [siblings](../../experiments/terminal/model.py) 只比较原型名和事件名，跨轨也可能命中，原命令保持现状。加入跨轨同名、同刻同音不同 ID、重排、复制和空集用例。
- CLI 和终端共用一份复核结果。分别列出保留、新增、移出和身份有冲突的成员，并显示旧值、新继承值、规则计算值和最终值。新增与消失要能分别看见，即使总数不变。条件匹配也不能充当旧引用的自动修复。
- 复用现有候选预览、整组撤销、重做、另存和显式改指。先试成员变化时预览再接受。取消后保留原会话，已知冲突继续阻止误用。用第二阶段的 ordinal、slot、beat 三例检查条件表达的是哪一种音乐意图。

### 3. 验证逐音例外与规则如何叠加

先试一个可解释的顺序。生成器给出继承值，具名规则计算一次，最后应用手工例外。以尾奏为例，界面和 JSON 都应能给出 `0.9 → 0.72 → 0.5`。撤掉手工例外后恢复 0.72，旁通规则后恢复 0.9。只改音高的例外不应冻结力度。

若选区内本来就有手调力度，同时预览“保留手调值”和“把手调值也乘以 0.8”的结果，再讨论采用哪种行为。先覆盖单条规则，遇到两条规则同时写入同一字段时显式报出重叠，暂缓设计通用排序系统。

### 4. 让试听能验证修改，也能跟上编辑

先把上面两组差分做成可复跑测试。比较力度时两版共用增益，避免各自归一化掩盖强弱变化。保留独立完整渲染作为校验。再用 [Estuary](../../experiments/nixscore/examples/estuary/song.nix) 验证多轨试听。

本机起步测量使用 8 轨、455 音，预热一次后依次把 `lead/home/1/curve/land` 的力度改为 0.46 至 0.50，步长 0.01。五次中位数如下。

| 调用 | 耗时 |
| --- | ---: |
| 构造修改并执行 Project.resolve | 79.8 ms |
| 对新结果执行 Transport.prepare，含分轨合成、混合和写 WAV | 1646.5 ms |
| 对同一结果再次 prepare，复用分轨，重新混合和写 WAV | 11.6 ms |

[终端播放器](../../experiments/terminal/transport.py)只缓存最近一个结果的分轨。改一个音就会重新合成全部轨道。以上为本机同步调用耗时，未计入后台排队、mpv 启动或声卡延迟。

建议先按轨复用未缩放的音频，混合前重新计算共用增益。验证改一个音时其余七轨可复用，改速度、音色、时长或尾音时受影响的轨道确实重算。记录复用原因、内存和耗时，把新旧结果与全量渲染对照。再根据测量决定是否需要更细的逐音缓存或局部渲染。

## 阶段完成条件与待定选择

核心验收是从终端完成开头那次创作，在 CLI 重开看到相同成员、计算过程和冲突，并能回读验证声音差分。把自编用例接入 `experiments/nixscore/verify.sh`。性能实验单独记录结果，不用单机耗时作为通用测试门槛。

建议先做第 1 项，把两种写法和实际保存内容摆在一起讨论。需要共同决定的有三件事。规则由工程还是会话管理，新增成员是否默认跟随，已有手调值和新规则谁先计算。暂不确定正式工程格式、长期绑定策略和实时音频后端。变速播放、跨音效果总线和更多乐谱简写留作独立实验。

## 复跑起步对照

从项目根目录用 Bash 运行。输出进入新的 `out/soften-…` 目录。最后一条复核预期报告冲突。下面只复现成员和力度，尚未加入自动重算功能。

```bash
(
set -eu
p=experiments/nixscore
r=$p/examples/revision
mkdir -p out
d=$(mktemp -d out/soften-XXXXXX)
cp "$r/phrase.nix" "$d/"
cat > "$d/inserted.nix" <<'NIX'
{ lib }:
let base = import ./phrase.nix { inherit lib; slots = 16; count = 5; layout = "inserted"; };
in base // {
  score = lib.mapNotes "accent" (n: n // { velocity = 0.9; }) base.score;
  tools.soften = n: { velocity = n.velocity * 0.8; };
}
NIX
run_workbench() { python -B "$p/workbench.py" "$@"; }
pair=(--target keys/intro/c/pulses/hit-4 --target keys/outro/c/pulses/hit-4)
run_workbench "$r/old.nix" scratch "${pair[@]}" \
  --expr 'apply (n: { velocity = n.velocity * 0.8; })' --save "$d/old.json"
run_workbench "$d/inserted.nix" --session "$d/old.json" inspect |
  jq '[.events[] | select(.target | endswith("/hit-4")) | .velocity]'
run_workbench "$d/inserted.nix" scratch "${pair[@]}" --tool soften --save "$d/pair.json"
run_workbench "$d/inserted.nix" scratch --all \
  --expr 'apply (n: if n.ref.event == "hit-4" then tools.soften n else {})' --save "$d/all.json"
run_workbench "$d/inserted.nix" --session "$d/old.json" scratch "${pair[@]}" --tool soften
run_workbench "$r/new.nix" --session "$d/old.json" review > "$d/review.json" || test "$?" = 1
jq 'map({target, code, destinations})' "$d/review.json"
)
```

本次另运行 `experiments/nixscore/verify.sh --assets`，102 项 Nix 断言、69 项 Python 测试、Node 试听页模拟和三份本地 MIDI 共 56,108 条消息检查通过。未向声卡输出。前期工作见[首轮实验](001-nixscore.md)、[第二阶段计划](002-nixscore-plan.md)和[第二阶段实验](002-nixscore.md)。
