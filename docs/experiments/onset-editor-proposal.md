# 终端单音编辑备选实验 · 音符移回原位，松键也要回去吗？

2026-12-29。接续[第八阶段的起音实验](008-onset.md)。以下对照已用现有 Nix 规则跑通。[第九阶段](009-nixscore-plan.md)先研究时间系统，本页留作后续单音编辑讨论。

## 用两次移动检验编辑意图

在[重开示例](../../experiments/nixscore/examples/onset/reopen.nix)里，音符 y 在第 1/2 拍起音，按住 3/8 拍。先把它向右移一格（1/12 拍），保持时长。再向左移一格，保持刚才的松键。起音回到了原位，松键却晚了一格。

| 操作后 | 起音 | 按键时长 | 松键 |
| --- | ---: | ---: | ---: |
| 原谱 | 1/2 | 3/8 | 7/8 |
| 右移，保持时长 | 7/12 | 3/8 | 23/24 |
| 左移，保持松键 | 1/2 | 11/24 | 23/24 |

[终端的移动操作](../../experiments/terminal/model.py)目前按相对继承起音的总偏移保存，回到原位时移除 `shift`。这对已有的平移操作成立。如果加入保持松键，单看总偏移就会漏掉这次修改。直接写死时长为 11/24 拍又会影响原型变化后的结果。

把原型时长改为 1/2 拍，分别重开两份编辑。跟随两次移动的版本在第 **13/12** 拍松键，手调固定时长的版本仍在第 **23/24** 拍松键。下面的命令在内存里保存并重开数据，不修改示例。

```sh
nix eval --json --file - <<'NIX'
let
  p = ./experiments/nixscore;
  inherit (import (p + "/onset.nix")) on explain;
  inherit (import (p + "/time.nix")) fraction;
  inherit (import (p + "/examples/onset/reopen.nix")) old longer target store load;
  inherit (import (p + "/examples/onset/ensemble.nix")) rule;
  onY = on (e: e.ref == target);
  later = onY (rule "shift" "later" { by = fraction 1 12; });
  back = onY (rule "shiftKeepOff" "back" { by = fraction (-1) 12; });
  hand = onY (rule "setGate" "hand" { value = fraction 11 24; });
  test = project: steps: (explain (load project (store steps)) target).timing.after;
in builtins.mapAttrs (_: project: {
  mixed = test project [ later back ];
  fixed = test project [ hand ];
}) { inherit old longer; }
NIX
```

## 建议的实验顺序

| 步骤 | 验收依据 |
| --- | --- |
| 单音手势 | 比较两种交互。切换模式只影响下一次移动，或按新模式重算本次编辑的全部位移。用上面的往返和连续两次右移检验。再把固定时长放在保持松键之前和之后，解释顺序差异。 |
| 保存与重开 | 用现有 Nix 步骤作对照，验证保存、重复重开、改原型及地址复用。逐步拒绝非正时长和越界起音。检查旧会话，包括已有手调与力度规则共存的情形。 |
| 终端与命令行 | 先做单音。终端能看到起音、时长和松键，能局部对听、取消、整次撤销和重做。命令行能解释相同的变化，遇到冲突时两边都能指出原因并暂停试听和导出。 |
| 工程复核 | 在《Estuary》原谱上分别编辑同一小节的四个弱拍，对照[第八阶段 A、B](008-onset.md)。核对其余 451 个音、MIDI 起止时刻、带反馈的缓存与全量渲染。 |

建议先试“切换只影响下一次移动”。这样切换时声音不变，左移时保留屏幕上刚看到的松键。用一步 Nix 操作表示一次移动便于验证，但不据此决定长期会话格式或要求保存每个鼠标事件。沿用现有普通平移作为默认行为。验证单音手势后再决定如何接入普通编辑层。
