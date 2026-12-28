# 5.3 · 保存的选区遇到新谱

2026-12-28。接续[整谱选区](005-velocity-score.md)。[会话实验](../../experiments/nixscore/velocity-session.nix)由 Nix 实现，使用独立标记 `velocity-study-1`。现有终端和 workbench 的旧会话读取路径保持原样。不要把实验 JSON 交给旧入口的 `--session`。

## 比较三种处理

```sh
p=experiments/nixscore/examples/rules/reopen.nix
nix eval --json --file "$p" report
nix eval --json --file "$p" takes.pending.reviews
nix eval --json --file "$p" --apply 's: (builtins.head (builtins.head s.takes.downstream.reviews).checks).candidates'
```

[示例](../../experiments/nixscore/examples/rules/reopen.nix)在旧谱中给 intro 和 outro 各自的第四个音减轻两成，给 outro 单独设置上限，然后保存。新谱在前面插入 pre，全曲原始力度从 0.8 变为 0.9。

| 操作 | pre | intro | outro | 下次还会查找新成员吗 |
| --- | ---: | ---: | ---: | --- |
| pending，沿用已接受的成员 | 0.90 | 0.72 | 0.60 | 会，列出 pre |
| accepted，接受新增成员 | 0.72 | 0.72 | 0.60 | 会，当前没有新增 |
| frozen，固定原来的两处 | 0.90 | 0.72 | 0.60 | 不会 |

在工程内部直接重算一个谓词，可以立即纳入新的演奏。保存带证据的会话时，普通谓词只保存当时选中的成员。用 `watch` 明确选择同轨、同原型、同事件名查询，后续才会出现新增候选。`refresh` 返回加入该组全部新成员的候选会话，旧值仍可拿来比较。它会先检查现有冲突，再对候选运行完整的组合，避免新选中的音在后续步骤里出错。`freeze` 删除查询，保留原有成员和依据。

## 地址还在，演奏已经移走

在 reused 谱中，旧 intro 的演奏迁到 bridge，新的演奏占用了原地址。[身份复核](../../experiments/nixscore/review.nix)返回 `reused-path`，带原证据、当前位置和候选。查询命中也不会把旧规则自动转给替代者。显式用 `retarget` 改指 bridge 后，只有这一个成员换用新证据。此时 intro 的替代者仍需单独决定是否加入。

| 诊断策略 | 失败的 lighter 组 | 与它共享 outro 的 ceiling 组 | 诊断中 outro 的值 |
| --- | --- | --- | ---: |
| downstream | 暂停 | 暂停，并指出上游 lighter | 0.90 |
| group | 暂停 | 使用剩下的有效输入计算 | 0.60 |

实验默认用 downstream，按组向后传递，依赖不相交的组仍能单独检查。group 有助于查看去掉故障组后其余规则的效果。**两种策略都禁止渲染有冲突的版本。** 旁通也会复核身份、版本和参数。应用函数越界、规则缺失、版本改变和参数不合法有独立的诊断。任意 Nix 函数内部的类型错误等仍可能直接终止求值。

手工例外在本实验里也是一步，作用范围为尾奏目标。移到开头得到 0.4，放在末尾得到 0.5。去掉这一步恢复 0.6。列表顺序、冲突传播和保存方式仍待共同决定。

## 只用 Nix 保存和重开

下面从根目录运行。文件写入新建目录，保留原有会话。

```sh
mkdir -p out
d=$(mktemp -d out/selection-XXXXXX)
nix eval --raw --file experiments/nixscore/examples/rules/reopen.nix encoded > "$d/old.json"
nix eval --json --file - -I "layer=$d/old.json" <<'NIX'
let
  p = ./experiments/nixscore;
  inherit (import (p + "/examples/rules/ensemble.nix")) new catalog summary;
  inherit (import (p + "/velocity-session.nix")) reopen;
  session = builtins.fromJSON (builtins.readFile <layer>);
  take = reopen { project = new; inherit catalog session; };
in { inherit (take) issues pending; events = summary take; }
NIX
```

- 首次保存时，`capture` 从选区提取数据。`save` 还会在原工程上比较闭包和[具名函数](../../experiments/nixscore/examples/rules/functions.nix)的成员、路径与结果，并检查 JSON 回读。会话记录工程 ID、步骤顺序、实例 ID、函数名和版本、参数、旁通、复核模式、可选查询及每位成员的证据。程序代码和导入路径由可信工程提供。
- `reopen` 按每个步骤分别复核。同一引用可以属于多个步骤，同一步内重复成员会报告冲突。`follow` 和 `exact` 沿用已有的身份判断，另检查成员是否离开原轨。重开总是从基础谱计算。
- 重新保存用 `encode { project = new; inherit catalog session; }`，保留旧证据。重新调用 `capture` 会按当前谱面重新选择。
- 保存检查只能比较当时输入下可观察到的行为。作者改变函数语义仍需递增版本。两个实现可能只在新输入上出现差异，也可能有未覆盖的分支。试验不把有限次求值当作任意 Nix 函数等价的证明。

[会话断言](../../experiments/nixscore/tests/velocity-session.nix)包含移动、删除、重排、复制、手调、组间传递、无关组、旧证据保存与非法参数。实测听音材料见[导出和性能记录](005-velocity-audio.md)。
