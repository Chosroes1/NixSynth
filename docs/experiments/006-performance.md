# 6.1 至 6.3 · 同一个音，为什么升高了却没有变轻？

2026-12-28。接续[第六阶段计划](006-nixscore-plan.md)。从仓库根目录运行以下命令即可复现前三组实验，只需要 Nix。

```sh
p=experiments/nixscore/examples/performance
nix eval --json --file "$p/chain.nix" paths.liftFirst
nix eval --json --file "$p/ensemble.nix" report
nix eval --json --file "$p/why.nix" unchanged
nix eval --json --file "$p/reopen.nix" report
```

## 把两条规则写成 Nix 函数

下面这段可以直接改。先试着把 `threshold` 从 72 提到 77，原来的 E4 升八度后是 E5，音高 76，便够不到减轻力度的门槛。也可以把最后一行中的两个步骤对调。

```sh
nix eval --json --file - <<'NIX'
let
  inherit (import ./experiments/nixscore/performance.nix) define run;
  lift = define "lift" (p: n: { pitch = n.pitch + p.semitones; });
  soften = define "byPitch" (p: n:
    if n.pitch >= p.threshold then { velocity = n.velocity * p.factor; } else {});
  octave = lift "octave" { semitones = 12; };
  touch = soften "touch" { threshold = 72; factor = 0.8; };
in run [ octave touch ] { pitch = 64; velocity = 0.9; }
NIX
```

[单音求值器](../../experiments/nixscore/performance.nix)按列表顺序传递音符。函数读取参数 `p` 和当前音符 `n`，可一次返回音高、力度或两者。返回 `{}` 表示此次不写入。原音中的演奏身份、轨道、拍位、时值和乐器参数继续保留。路径记录调用 ID、名称、参数、旁通、输入、输出和实际写入的字段名。写回相同数值也会记录。输入和输出快照只摘取音高与力度，不能据此推断函数读过哪些字段。

每一步完成时都检查结果。沿用离线乐器的音高范围 0 至 127，支持小数，力度为 0 至 1。发出范围外的音高，后面再用常量覆盖，仍会报错。返回 `at`、`track` 等其他字段也会失败。旁通会检查步骤及参数，跳过函数调用。任意 Nix 代码中的类型错误等仍可能直接终止求值。

## 原谱选区与当前音符

[整谱示例](../../experiments/nixscore/examples/performance/ensemble.nix)中，前奏和尾奏来自同一生成器。只看尾奏的第四个音，原始值为 64 和 0.90。下表略去浮点尾差。

| 版本 | 第二个动作及其依据 | 最终音高 | 最终力度 |
| --- | --- | ---: | ---: |
| liftFirst | 已选中尾奏，力度函数读到移调后的 76 | 76 | 0.72 |
| liftLast | 先按 64 判断力度，再移调 | 76 | 0.90 |
| originalPitch | 先移调，第二步的高音选区在本轮输入谱上看到 64，未选中 | 76 | 0.90 |
| reselect | 把移调结果作为下一轮输入，再选高音 | 76 | 0.72 |
| manualFirst | 手调 0.50，再移调、减轻 | 76 | 0.40 |
| manualLast | 移调、减轻，再手调 0.50 | 76 | 0.50 |

写作时有两种自然的表达。想让原来选定的那几个音继续接受处理，就把条件写进规则函数。想让新产生的高音构成下一组选区，就显式传递上一次的 `take.score`。后者将前一轮的路径保留在 `steps`，本轮另有 `performancePath`。传入同一份处理结果再次执行移调会继续升高音符。会话重开则从基础谱开始。

- [共享的整谱求值](../../experiments/nixscore/rule-score.nix)对每步先在输入谱选择成员，再按完整的结构化引用找到前一步的音符。同一个组有一个成员越界，整组都不提交。未选中的事件原样保留。两代实验各自提供写入和比较函数，原力度实验仍使用标量与 `velocityPath`。
- `compare` 仅比较同源谱。查看 `ensemble.nix` 的 `comparisons.order`，两个选区交换顺序只改变交集中的一个音。查看 `comparisons.masked`，末尾手调让最终结果一致，`changed` 为空，`unchanged` 只列出路径有差异而最终值相同的音。
- [单音解释](../../experiments/nixscore/performance-score.nix)将组成员、执行路径和旧选区复核结果合起来。用 `why.nix` 查询 `skipped`、`unchanged`、`same`、`bypassed` 可以分别看到未选中、选中后未写、写回同值和旁通。另有 `pending`、`blocked` 与 `missing`。存在冲突时 `output` 为 `null`，诊断中的局部值不能作为最终乐谱使用。

## 重开时谁跟着生成器走？

[会话示例](../../experiments/nixscore/examples/performance/reopen.nix)把前奏和尾奏的第四个音一起升八度，只有尾奏再按音高减轻。另给尾奏第五个音手调 0.50，作为互不相交的对照。旧谱力度 0.80，新谱变为 0.90 并增加 pre。

```sh
p=experiments/nixscore/examples/performance
nix eval --json --file "$p/why.nix" pending
nix eval --json --file "$p/why.nix" blocked
nix eval --json --file "$p/why.nix" reused
nix eval --json --file "$p/why.nix" repaired
```

- 新的 pre 等待接纳。原两句按新谱重算，各升一次。接纳后 pre 也升八度。冻结会取消后续查询。普通谓词只保存当时的选区，显式 `watch` 的查询仍限同轨、同原型、同事件名。
- 旧演奏移到 bridge，而 intro 原地址已被替代时，复核给出 `reused-path` 和候选。手动改指 bridge 后，替代者仍需单独决定是否接纳。若旧目标已删除，仍可用旧引用查明失败原因。
- 默认 `downstream` 暂停整个移调组以及与它相交的后续组。第五个音可独立检查。`group` 允许查看忽略故障组后的模拟结果。两种策略下 `take.score` 都拒绝未解决的冲突，`take.after.issues` 也会阻止试听和导出。

### 按成员暂停会多拦下什么？

同一个尾奏音上，无条件减轻两成只读力度，却也会被上游的移调冲突暂停。运行下面这个独立对照。

```sh
nix eval --json --file experiments/nixscore/examples/performance/dependencies.nix
```

[对照代码](../../experiments/nixscore/examples/performance/dependencies.nix)假定只缺上一步的音高。第一种做法把未知音高替换成 `throw`，然后用 `tryEval` 和 `deepSeq` 强制求值。只读力度的函数得到 0.72，按音高减轻的函数不能完成。但第三个函数自己捕获错误，返回了 0.25，修复后实际结果是 0.72。一次成功的探测无法证明函数独立于音高。

第二种做法在这个小例子里明确限定每个函数能够得到的输入。只给独立函数传力度，得到与修复后一致的 0.72。需要音高的两个函数都等待复核。这个例子只讨论当前音符上的两个字段，未解决闭包捕获的外部依赖或任意函数潜在的写入范围。现有会话继续按成员暂停，探测结果不会发布到渲染器。

## 只保存数据

[会话实现](../../experiments/nixscore/rule-session.nix)复用原有的身份复核和改指逻辑。新实验使用独立的 `performance-study-1` 标记。函数定义留在[可信工程](../../experiments/nixscore/examples/performance/functions.nix)里。保存时检查当前输入下的选区、路径、结果和 JSON 往返。作者改变函数含义仍需更新版本。原有 `velocity-study-1` 和终端会话都不会自动转换。

在仓库根目录保存，再从不同谱面重开。文件写入新建目录。

```sh
mkdir -p out
d=$(mktemp -d out/performance-session-XXXXXX)
nix eval --raw --file experiments/nixscore/examples/performance/reopen.nix encoded > "$d/old.json"
nix eval --json --file - -I "layer=$d/old.json" <<'NIX'
let
  p = ./experiments/nixscore;
  inherit (import (p + "/examples/performance/ensemble.nix")) new catalog target;
  inherit (import (p + "/performance-session.nix")) reopen;
  inherit (import (p + "/performance-score.nix")) explain;
  session = builtins.fromJSON (builtins.readFile <layer>);
  take = reopen { project = new; inherit catalog session; };
in { inherit (take) issues pending; note = explain take target; }
NIX
```

预期没有冲突，`pending` 有一项 `octave`，尾奏目标输出 76 和约 0.72。后续见[声音、MIDI 和文件回读](006-performance-audio.md)。
