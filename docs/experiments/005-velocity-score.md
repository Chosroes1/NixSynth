# 5.2 · 在一份原谱上组合多个力度选区

2026-12-28。接续[单音实验](005-nixscore-plan.md)。以下命令只需 Nix。在仓库根目录运行即可。

```sh
p=experiments/nixscore/examples/rules
nix eval --json --file "$p/ensemble.nix" report
nix eval --json --file "$p/ensemble.nix" takes.fixed.groups
nix eval --json --file "$p/ensemble.nix" --apply 's: s.summary s.takes.swapped'
```

[示例工程](../../experiments/nixscore/examples/rules/ensemble.nix)用同一个生成器写出每句五个音的两份谱。第一条命令输出每句第四次触发的最终力度，第二条从规则反查成员，第三条从音符查看每一步。表内省略浮点尾差。

| 版本 | pre | intro | outro |
| --- | ---: | ---: | ---: |
| original，旧谱 | — | 0.64 | 0.60 |
| fixed，新谱只处理原来两句 | 0.90 | 0.72 | 0.60 |
| dynamic，新谱包含新句 | 0.72 | 0.72 | 0.60 |
| swapped，交换两条规则 | 0.90 | 0.72 | 0.48 |
| manualFirst，把 0.5 当输入 | 0.90 | 0.72 | 0.40 |
| manualLast，把 0.5 当最终值 | 0.90 | 0.72 | 0.50 |

## 用 Nix 写一条自己的规则

以下例子给每句第四个音的力度加入一点弯曲。将 `amount` 改为 0 或 1，可以在保留原值和取平方之间比较。这里只改工程里的函数，执行器无需认识 `curve` 这个名字。

```sh
nix eval --json --file - <<'NIX'
let
  p = ./experiments/nixscore;
  inherit (import (p + "/examples/rules/ensemble.nix")) new;
  inherit (import (p + "/velocity.nix")) define;
  inherit (import (p + "/velocity-score.nix")) on perform;
  curve = define "curve" ({ amount }: n:
    (1 - amount) * n.velocity + amount * n.velocity * n.velocity);
  rule = on (e: e.ref.event == "hit-4")
    (curve "touch" { amount = 0.5; });
  take = perform { inherit (new) score; steps = [ rule ]; };
in map (e: e.effective.velocity) take.after.events
NIX
```

这次 15 个音里有三个从 0.9 变成 0.855。这里的 `curve` 是函数名，`touch` 是本次调用的 ID。把同一函数用在两处，可以给每次调用不同的参数和 ID。换序只要改列表次序。旁通时给某一步合并 `{ bypass = true; }`，其输入原样流向下一步。

[整谱求值](../../experiments/nixscore/velocity-score.nix)分开处理两件事。

1. 每一个选择函数都读取同一份原谱事件，能看到结构化引用和乐谱值。即使先把某个音调轻，后面按原力度选择的规则仍会选中它。相同音高和拍位不参与身份判断。任意谓词可以直接写在工程里。
2. 规则函数读取参数和音符。输入力度是前一步的输出，其余字段仍由原音提供。只有属于该步选区的音才执行函数。用 `builtins.foldl'` 消费列表，按结构化引用保存已有结果。重复步骤 ID、重复事件引用会拒绝求值。组内某一个输出越界时整组暂停，避免只有部分成员通过。

`take.after` 保留继承值、有效值、逐步路径和冲突。适合诊断，也可在无冲突时交给现有离线渲染器。`take.score` 生成可继续组合的乐谱，保留原有事件顺序、来源位置、原型和生成步骤，只给命中的音追加力度步骤。存在冲突时请求该乐谱会报错。再次求值从基础谱开始。显式把处理过的乐谱交给下一次求值，会叠加新的效果。

## 同样的声音可以有不同的来源

```sh
nix eval --json --file experiments/nixscore/examples/rules/ensemble.nix comparisons.masked
```

给尾奏最后加一条手工 0.5，再交换它前面两条规则。内部结果分别是 0.60 和 0.48，最后都被覆盖为 0.5。`compare` 的 `rows` 保留两条路径，`changed` 为空，`sameVelocity` 只有尾奏目标。这里按步骤比较的范围限于同一份源谱，输入改变或有冲突时先复核。实际渲染的 15 个音全部复用，混音逐样本相同。

[整谱断言](../../experiments/nixscore/tests/velocity-score.nix)还检查同时同音、跨轨同名、事件列表重排、来源保留、重复使用同一函数及旁通。[独立对照](../../experiments/nixscore/tests/test_velocity_study.py)使用固定种子 712 生成 80 组步骤和选区，逐项检查步骤 ID、输入与输出。接下来见[旧选区和冲突传播](005-velocity-session.md)。
