# 第十二阶段 · 单音移回原位，松键跟着回去吗？

2026-12-29。接续[单音编辑提案](onset-editor-proposal.md)和[时间标记的移动与修复](011-marker-review.md)。12.1 至 12.4 已完成一轮实验。下面的对照复用[第八阶段](008-onset.md)的 Nix 规则。选择保留步骤时使用独立的实验会话标识，普通平移和固定时长仍可按旧格式保存。长期格式仍待讨论。

## 试用单音编辑

从项目根目录运行。两个音的示例由 ChatGPT（Codex）编写。

```sh
p=experiments/nixscore/examples/onset/pair.nix
python -B experiments/terminal/studio.py --project "$p"
```

调低音量。按 → 选中第二个音 y，按 `i` 编辑，再按 →、`k`、←。观察起音回到 1/2，松键停在 23/24。按 `a` 和 `b` 局部对听。可以听听第二个音的衰减是否有变化，拨弦的整音归一化也可能影响起音电平。

- 按大写 `S` 保留步骤并提交，再用 `:gestures` 复核。也可按大写 `F` 固定时长并提交。按 `u` 撤销、`r` 重做。按 `:q!` 再按 Enter 退出并丢弃未保存的修改。
- 重新从原谱进入编辑，按 `g` 输入 `1/4` 再按 Enter，按 `k`、→。取消整次编辑后交换两步，比较下表后的顺序实验。大写 `G` 恢复继承时长，保留起音偏移。
- 卷帘中可拖动选中的音。松开鼠标时按总位移计算一次，同时改变音高和起音的操作一起验证。若锁定松键后时长不再为正，保留上一次有效草稿。

以下命令只预览，最后一条预期返回 1。第一步已把时长缩短到零，后续手调会标为 `blocked`。

```sh
cli=experiments/nixscore/workbench.py
y=glass/bar/pair/y
python -B "$cli" "$p" gesture "$y" move=1/12 lock=-1/12
python -B "$cli" "$p" gesture "$y" gate=1/4 lock=1/12
python -B "$cli" "$p" gesture "$y" lock=1/12 gate=1/4
python -B "$cli" "$p" gesture "$y" lock=3/8 gate=1/4
```

## 12.1 先比较两种切换方式

以四分音符为一拍，松键位置等于起音加按键时长。平移保持时长，锁定松键则保持这一步开始前的松键位置。两种操作都在音乐时间上计算。乐器释放和混音尾音单独处理。

音符 y 从 1/2 拍开始，按住 3/8 拍，在 7/8 拍松键。先平移向右一格（1/12 拍），再切换到锁定松键。此后分两次独立试验，一次向左，一次继续向右。下表列出每一步的松键位置。

| 切换方式 | 第一次右移 | 只切换模式 | 再左移一格，起音回到 1/2 | 再右移一格，起音到 2/3 |
| --- | ---: | ---: | ---: | ---: |
| 仅影响后续移动 | 23/24 | 23/24 | 23/24 | 23/24 |
| 用新模式重算本次全部位移 | 23/24 | 7/8 | 7/8 | 7/8 |

建议保留默认平移，先试第一种。切换本身不会改变声音，下一次移动可以直接参考屏幕上的松键位置。往返后时长从 3/8 变成 11/24。[终端当前的移动逻辑](../../experiments/terminal/model.py)在净位移为零时移除 `shift`，此时还需要保留时长变化。

以下命令在项目根目录运行。用现有规则分别模拟保留第一步和重算第一步，再交换固定时长与锁定松键的顺序。结果只在内存中求值。

```sh
nix eval --json --file - <<'NIX'
let
  p = ./experiments/nixscore;
  inherit (import (p + "/time.nix")) fraction add;
  inherit (import (p + "/onset.nix")) run;
  inherit (import (p + "/examples/onset/ensemble.nix")) rule;
  input = { at = fraction 1 2; duration = fraction 3 8; pitch = 76; velocity = 0.7; };
  move = mode: id: ticks: rule mode id { by = fraction ticks 12; };
  shift = move "shift" "first" 1;
  lock = move "shiftKeepOff";
  right = lock "right" 1;
  left = lock "left" (-1);
  fixed = rule "setGate" "hand" { value = fraction 1 4; };
  off = steps: let n = (run steps input).note; in add n.at n.duration;
  compare = first: map off [ [ first ] [ first left ] [ first right ] ];
in {
  beforeSwitch = off [ shift ];
  subsequent = compare shift;
  recalculate = compare (lock "first" 1);
  fixedFirst = off [ fixed right ];
  fixedLast = off [ right fixed ];
}
NIX
```

先固定为 1/4 拍，再锁定松键向右移动，松键仍在 3/4 拍。交换顺序，最后从 7/12 拍起按住 1/4 拍，松键在 5/6 拍。两次操作相差一格。[终端测试](../../experiments/terminal/test_gestures.py)已验证键盘和拖动到同一位置时结果一致。

## 12.2 保存与重开

用[提案中的重开命令](onset-editor-proposal.md)作对照。把原型时长从 3/8 改为 1/2，按 `follow` 跟随同一实例。

| 保存的编辑 | 原谱松键 | 改原型后松键 |
| --- | ---: | ---: |
| 平移右移一格，再锁定松键左移一格 | 23/24 | 13/12 |
| 手动固定时长为 11/24 拍 | 23/24 | 23/24 |

[重开断言](../../experiments/nixscore/tests/onset.nix)在 `onset-study-1` 下复现了上表。还验证了另一个区别。先锁定松键右移 1/12 拍，再设为 5/24 拍。把原型时长改为 1/12 拍，按序重放应在第一步报告 `invalid-duration`。若只保存平移和最终时长，重开会成功，中间的冲突也随之消失。

在项目根目录运行。下面先用原谱保存两步，再从同一份会话导出固定结果。用两个独立入口改变原型时长，保留同一工程 ID 和演奏身份。

```sh
mkdir -p out
d=$(mktemp -d out/reopen-XXXXXX)
p=experiments/nixscore/examples/onset/pair.nix
cli=experiments/nixscore/workbench.py
y=glass/bar/pair/y
printf '(import ../../experiments/nixscore/examples/onset/reopen.nix).longer\n' > "$d/longer.nix"
printf '(import ../../experiments/nixscore/examples/onset/reopen.nix).phrase { gate = { num = 1; den = 12; }; }\n' > "$d/shorter.nix"
python -B "$cli" "$p" gesture "$y" move=1/12 lock=-1/12 --keep-steps --save "$d/replay.json"
python -B "$cli" "$p" --session "$d/replay.json" gesture "$y" --freeze --save "$d/fixed.json"
for version in replay fixed; do
  python -B "$cli" "$d/longer.nix" --session "$d/$version.json" trace "$y"
done
```

原谱的两版音频逐样本一致。在 104 BPM、44.1 kHz 下，改长原型后第二个音均于第 12721 帧起音，按序重放在第 27562 帧松键，固定时长在第 24382 帧松键。两者相差 3180 帧，约 72 毫秒。

- [实验会话](../../experiments/nixscore/project.py)用 `nixscore-gesture-study-1` 标记含有步骤的修改层。每个目标沿用原来的绑定证据，`edit.gestures` 仅保存有序的操作名和有理数。一次拖动只记一步。函数表由当前程序提供，文件不包含可执行表达式。去掉所有步骤后恢复适用的旧格式。
- [重新求值](../../experiments/nixscore/apply.nix)先复核身份和旧的手调值，再从该音当前值重放步骤。起音逐步限制在 `[0, score.length)`，松键允许越过片段末尾。只在全部通过后应用该音的结果。保留原来的力度规则顺序，时间步骤不改变规则输入的定义。
- 反复重开不会重复叠加。地址被其他实例占用、`exact` 快照发生变化时先报告绑定冲突。旧平移、固定时长、手调力度、力度规则和时间标记可与步骤共存。给已有步骤的音追加平移用 `gesture`，避免通过 `edit --shift` 改写其输入。

## 12.3 终端与 CLI

[命令行与终端](../../experiments/nixscore/gestures.py)共用 [Nix 单音步骤](../../experiments/nixscore/gestures.nix)。沿用上节变量，以下第二条命令预期返回 1。原型缩短后，第一步已无效，第二步暂停。第三条命令只移除第一步，保留后面的固定时长，修复结果另存。

```sh
python -B "$cli" "$p" gesture "$y" lock=1/12 gate=1/4 --keep-steps --save "$d/ordered.json"
python -B "$cli" "$d/shorter.nix" --session "$d/ordered.json" review
python -B "$cli" "$d/shorter.nix" --session "$d/ordered.json" drop-step "$y" 1 --save "$d/repaired.json"
python -B experiments/terminal/studio.py --project "$d/shorter.nix" --session "$d/ordered.json"
```

终端显示 `invalid-duration` 和步骤编号。用 `:gestures` 查看阻塞关系，Esc 收起，`:dropstep 1 1` 从第一条修改中移除第一步，`u` 撤销修复。仍有冲突时暂停试听与导出。注意 `:drop 1` 会删掉整个目标的修改。

## 12.4 工程复核

第一轮使用普通会话在《Estuary》原谱上逐个编辑同一小节的四个弱拍，各推迟 1/6 拍。A 平移，B 锁定松键后固定时长。与[第八阶段 A、B](008-onset.md#84-导出试听与缓存)的事件和 WAV 一致，其余 451 个音不变。480 PPQ 下两版起音均推迟 80 tick，只有 A 的松键也推迟 80 tick。带反馈的增量渲染与全量重算逐样本一致，每次复用 445 个音。未做真人听测。

[跨变速点的长音测试](../../experiments/nixscore/tests/test_gestures.py)把《Sketch · Time》的长音从 q=6 移到 q=7。q=8 从 120 降到 60 BPM。在 44.1 kHz 下，两版均于第 154350 帧起音，平移版于第 264600 帧松键，锁定版于第 220500 帧松键。

第二轮用[带反馈的原谱](../../experiments/nixscore/examples/onset/original.nix)保存四个单音的步骤并重开。A 每个音执行 `move=1/6`，B 每个音执行 `lock=1/6`。再次核对了 455 个音、MIDI 消息、带反馈的分块与增量渲染。两版 WAV 和差分与第八阶段逐样本一致。

本轮限于单音。弱起、渐变速度、连续表情和多音结构化编辑留给后续阶段。
