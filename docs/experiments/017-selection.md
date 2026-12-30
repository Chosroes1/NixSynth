# 第十七阶段 · 固定选区与多音操作

## 17.1 · 只读多音选区

[命令行用法](../manual.md#命令行只读选区) · [实现](../../experiments/nixscore/selection.py) · [测试](../../experiments/nixscore/tests/test_selection.py)

本轮尝试在一次普通工程求值中解释选区。时间按生效起音 `at` 比较，用有理数拍位，成员按起音、完整地址排序。`inheritedAt` 保留会话编辑前的起音。和弦只表示同时开始的事件，包含静音音符，不分析和声功能。范围内仍在延音的前一音不会自动入选。

来源按 `ref` 的路径、原型名和事件名区分，另列轨道与实例标记 `occurrence`。身份规则沿用原有复核口径。生成器可给出 `ordinal`、`slot`、`beat` 等规则和生成位置。缺省时，有实例标记记作 `named`，否则为 `unverified`。

用 ChatGPT（Codex）原创的旧版生成工程，从根目录运行以下命令。

```sh
python -B experiments/nixscore/workbench.py experiments/nixscore/examples/revision/old.nix \
  select --family keys/intro/c/pulses/hit-4 --identity ordinal
```

两个成员的 `identity.point.at` 都是原型内的 9/4 拍。实例 `first` 和 `last` 的工程起音分别为 9/4 和 25/4 拍。另在 Sketch 临时会话把和弦右声部改成与左声部同音并静音，仍能查到两个地址。把左声部单独后移 1/3 拍时，范围 [4/3, 2) 只选中左声部。

合法空选区返回 0，未知锚点或无效范围返回 2。存在音符复核问题时返回 1，列出当前可解析的成员和全局 `issues`。此时锚点可能已被另一实例占用。查询不保存绑定，跨版本重查不能保证成员相同。

## 17.2 · 固定成员的可撤销操作

[操作手册](../manual/batch.md) · [选区复核和变换](../../experiments/nixscore/batch.py) · [调律感知的移调](../../experiments/nixscore/batch.nix) · [工程测试](../../experiments/nixscore/tests/test_batch.py) · [终端测试](../../experiments/terminal/test_batch_ui.py)

本轮实验把一个 `batch` 记录放在会话编辑列表末尾，标识为 `nixscore-batch-study-1`。记录包括已解析的查询、操作和逐音证据。移除记录即可恢复原有的时间步骤、绝对音高、力度例外与规则绑定。工程原型和生成器仍在 Nix 中。旧会话无需迁移。

1. 用当前谱面和原有编辑层得到操作前的快照。先处理音符身份复核、手调、时间步骤和力度规则。按 17.1 的语义查一次，保留每个成员的完整引用、原型、生成步骤、继承值、生效值和静音状态。
2. 重开时重新求值底层，比较查询及证据。地址复用、生成坐标变化、新增匹配、原型变化等都进入复核。任何不一致都会阻止整组生效。只按地址标记时，其他地址上的新增音不会入选。原有力度规则的待加入成员仍由原规则复核。
3. 用固定地址从同一快照取音。转位按极端音高整层移动，保留同音的独立引用。音高沿用 Nix 的 `score.transpose`，支持已调律的音。移位使用精确拍数，不移动轨道踏板。只在副本上重算连奏、释放和声音边界，全部通过后才交给试听或导出。因邻音变化而重新连接的事件列在 `neighbors` 中。

### 对照结果

- **范围漂移**　先把一个音锁定终点后推 1/12 拍。选 [4, 25/6) 并后移 1/3 拍，三个起音都离开原范围。重开后仍是 53/12、13/3 和 13/3 拍。再用 `select` 查询原范围返回零个音。
- **未移动的和弦成员**　向上转位只移动最低声部。另在副本里把中声部从 66 改成 67，复核报告包含 `origin.pitch` 的两版值。即使这个声部在转位中保持原位，低音也暂停移动。新增同刻声部同样阻止整组生效。显式只标记两个旧地址时，新增音不参与。
- **生成变化**　在 Five to Seven 中按 `hit-4` 同源查询，换成新版工程后检测到旧路径复用、生成坐标改变和新的匹配。Group Pulses 改变第二小节开始的拍组后，第一小节仍匹配，但全部成员暂停移调。可用下面的命令复现前一个实验，最后一条预期返回 1。

```sh
cli=experiments/nixscore/workbench.py
p=experiments/nixscore/examples/revision
d=$(mktemp -d)
python -B "$cli" "$p/old.nix" batch --family keys/intro/c/pulses/hit-4 --transpose 3 --save "$d/group.json"
python -B "$cli" "$p/new.nix" --session "$d/group.json" batch-review
```

- **声音**　按手册对 ChatGPT（Codex）原创的 [Paper Fold](../../experiments/nixscore/examples/fold.nix) 第二遍首和弦向上转位。三个成员的音高从 62、66、69 变为 74、66、69。A、B、差分均为 44100 Hz 双声道、24 位 PCM、232848 帧。共用增益，回读峰值约 0.783、0.850、0.331。差分非零帧从 110251 到 177721（从零计），前一遍保持相同。终端无声后端另回读局部 A/B 文件，离线页用 Node 模拟播放和切换。没有真人听测。

### 边界

快照证据比较保守。即使只有音色参数变化也会暂停，多成员时保存完整证据会增加会话体积。同地址且全部可见证据相同的替换无法辨认。暂时只允许在普通编辑层上放一组操作。多组叠加、逐成员重绑及允许某类字段跟随原谱变化，仍需讨论。
