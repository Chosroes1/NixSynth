# 第六阶段 · 尾奏升高八度后，力度规则听从哪个音高？

2026-12-28。接续[第五阶段力度规则](005-velocity-score.md)。6.1 至 6.4 已实现并通过自动化检验。下文保留最初的实验安排和独立对照。长期接口和会话格式尚未确定。

实现和复跑方法见[规则、选区和冲突](006-performance.md)、[离线试听与文件回读](006-performance-audio.md)。

## 先用现有实现做对照

在[第五阶段的新谱](../../experiments/nixscore/examples/rules/ensemble.nix)中，只选尾奏第四个音。把它升高八度，再让音高达到 72 的音减轻两成。交换顺序，比较同一个音。两次都按演奏身份和触发序号选中它，音高判断写在力度函数里。

| 实测顺序 | 力度函数读到的音高 | 最终音高 | 最终力度 |
| --- | ---: | ---: | ---: |
| 先移调，再调力度 | 76 | 76 | 0.72 |
| 先调力度，再移调 | 64 | 76 | 0.90 |

原音是 64，力度 0.90。表中力度已舍入。从根目录运行下面的命令可复现。这里特意把两次变换分开调用，作为后续实验的独立对照。

```sh
nix eval --json --file - <<'NIX'
let
  p = ./experiments/nixscore;
  inherit (import (p + "/examples/rules/ensemble.nix")) new;
  inherit (import (p + "/score.nix")) mapNotes;
  inherit (import (p + "/velocity-score.nix")) on perform;
  inherit (import (p + "/velocity.nix")) define;
  target = n: n.occurrence == "last" && n.identity.point.ordinal == 4;
  lift = mapNotes "lift" (n: if target n then n // { pitch = n.pitch + 12; } else n);
  byPitch = define "byPitch" (_: n:
    if n.pitch >= 72 then n.velocity * 0.8 else n.velocity);
  soften = score: (perform {
    inherit score;
    steps = [ (on (e: target e.value) (byPitch "touch" {})) ];
  }).score;
  show = score: map (e: { inherit (e.value) pitch velocity; })
    (builtins.filter (e: target e.value) score.events);
in {
  before = show new.score;
  liftFirst = show (soften (lift new.score));
  liftLast = show (lift (soften new.score));
}
NIX
```

[mapNotes](../../experiments/nixscore/score.nix) 能改音高，但只追加操作标签，连没改的音也带有标签。[力度求值器](../../experiments/nixscore/velocity-score.nix)能记录成员、输入和输出，但同一组步骤之间只能传递力度。[旧会话实验](../../experiments/nixscore/velocity-session.nix)也只会重开力度步骤。第六阶段值得验证的是，能否在一份有顺序的 Nix 步骤列表里表达两种变换，让作者能查清谁被选中、每步读到了什么、重新打开后是否仍改对了音。

## 建议的实验顺序

1. **6.1 单音与顺序。** 先只试音高和力度。每步读到上一步的音符值，保留原始输入供对照。复现上表，旁通移调后恢复 64 和 0.90。再把原音改成 60，验证升到 72 时恰好触发减轻。逐步检查中间结果，后续手调不能掩盖非法值。
2. **6.2 选区与计算。** 把第二步改成“只选原谱中音高达到 72 的音，再无条件减轻”。即使先移调，原音 64 也不应入选。对照上表第一行，区分“没选中”和“选中后函数保持原值”。核对同刻同音、跨轨同名、事件重排和重叠选区。保留事件引用、来源、拍位、时值及片段长度。
3. **6.3 保存与复核。** 使用独立实验数据，比较直接组合与具名函数重开。复用[身份复核](../../experiments/nixscore/review.nix)，覆盖插入、移动、旧地址被占用、复制、删除与显式改指。重新计算不得重复升八度。上游移调失效时，检查依赖其音高的力度步骤能否说明暂停原因，无关组仍能诊断。另做同一音上力度函数只读力度的对照，评估按成员暂停会多拦下哪些组。
4. **6.4 导出与回读。** 短例和《Estuary》各选一个目标。用现有 MIDI、WAV 和分轨缓存交叉检查。短例两种顺序应有相同的最终音高和时间，只有目标的 note-on 力度不同。另加末尾手调 0.50，预期两版计算路径不同，最终演奏和音频相同。多轨例对照增量与全量结果，检查差分是否延伸到反馈尾部。

## 需要共同决定的地方

- 建议先沿用手调默认在后，显式前置时作为规则输入。第 6.2 组先让选区读取本轮输入谱，规则函数读取当前音符。若需要按移调后的音高重新选区，可显式把结果谱交给下一轮。
- 建议先沿用按相交成员向后暂停，跳过故障组只作诊断。两种策略下有冲突的结果都不能试听或导出。不假设能自动推断任意 Nix 函数读取了哪些字段。
- 建议保留工程里的自由函数和会话里的具名版本引用。暂不迁移旧会话，不改终端、播放后端或混音图。先用两种字段检验设计，再商量时值、起音和乐器参数是否适合同一套做法。
