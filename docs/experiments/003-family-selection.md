# 3.2 · 新插入的乐句也要轻两成吗？

2026-12-27。接续[固定选区](003-velocity-rules.md)，这次给一组音保存查询条件。每次打开工程或执行 `:reload` 都会重新查询。已经接受的成员沿用原来的身份复核和力度计算，新增候选须预览后再接受。这个默认行为和会话格式均为实验。

## 从两遍变成三遍

在 Bash 中从项目根目录运行。下面用旧谱的一个音指定查询条件，用插入新段落后的谱查看变化。输出放入独立目录。

```bash
p=experiments/nixscore
r=$p/examples/rules
mkdir -p out
d=$(mktemp -d out/family-XXXXXX)
run_workbench() { python -B "$p/workbench.py" "$@"; }
run_workbench "$r/old.nix" rule soften --family keys/intro/c/pulses/hit-4 --save "$d/old.json"
current=("$r/inserted.nix" --session "$d/old.json")
run_workbench "${current[@]}" members
run_workbench "${current[@]}" refresh soften --listen "$d/listen"
run_workbench "${current[@]}" refresh soften --save "$d/full.json"
run_workbench "${current[@]}" freeze soften --save "$d/fixed.json"
```

打开输出中的 `listen/listen.html`。A 使用已接受的两个成员，B 加入第三个成员。两版使用同一份新编排，同一组手工修改和同一增益。按 3 听差分，只有 pre 的第四次触发和尾音。

| 实例 | 绑定时的力度 | 新继承值 | 规则值 | A 原选区 | B 接受新增 |
| --- | ---: | ---: | ---: | ---: | ---: |
| pre 新增 | — | 0.9 | 0.72 | 0.9 | 0.72 |
| intro 保留 | 0.8 | 0.9 | 0.72 | 0.72 | 0.72 |
| outro 保留 | 0.8 | 0.9 | 0.72 | 0.72 | 0.72 |

## 终端操作

在同一终端里打开尚未接受新成员的会话。

```sh
python -B experiments/terminal/studio.py --project "${current[@]}"
```

- `:members` 展示每条动态规则的条件、地址和上表各列。PgUp、PgDn 滚动，Esc 收起。用 `:rules` 查看已经绑定的成员及复核编号。
- `:refresh soften` 预览全部新增成员。按 a、b 听两版，Esc 取消，Enter 提交。按 u 撤销整组，r 重做，`:w` 另存。
- `:freeze soften` 固定已接受的成员。此后它们仍会按新谱重算力度。若只想暂缓决定，取消预览即可，下次仍能看到候选。
- 从头创建时，打开 [old.nix](../../experiments/nixscore/examples/rules/old.nix)，按三次 → 到达第四次触发，输入 `:rule soften family`，按 Enter 确认。条件取自光标音，忽略已有标记。可加 `exact` 或 `follow`。原有的 `:select siblings` 仍可跨轨选择，配合 `:rule soften` 得到固定选区。

## 复核策略

`family` 匹配继承值中的轨道名、结构化引用的原型名和事件名。本例为 `keys`、`pulses`、`hit-4`。改变音高或拍位不会改变查询条件。第四次触发、格号 9、第 9/4 拍由生成器给出不同事件名，改密度和网格后分别跟随第 4、第 3、第 5 次触发。

[规则复核](../../experiments/nixscore/rules.py)先核对每一条旧记录，再与整份新谱中满足条件的地址比较。CLI 的 `members` 与终端使用相同的结果。

| 状态 | 处理 |
| --- | --- |
| kept | 地址匹配且该成员已通过复核。同组有冲突时整组暂停 |
| added | 新候选。仅查询或保存旧会话不会让它生效。已有手工例外继续优先 |
| removed | 地址消失或离开原轨。保留旧证据和原因，等待显式处理 |
| conflict | 地址仍命中，但身份、快照或规则复核失败。不会给替代者应用旧规则 |

只有新增候选时，原选区仍可播放和导出。此时 `check` 的 `pendingFamilies` 列出待看的规则，退出码为 0。有旧引用冲突时返回 1，阻止试听、导出和接纳新成员。候选计算越界、与现有规则重叠等情况会拒绝整组新增，原会话保持不变。

用 [reused.nix](../../experiments/nixscore/examples/rules/reused.nix) 配合 `old.json` 可以复现路径被复用。先看 `:members`，再用 `:candidate 1 1` 定位并用 `:retarget 1` 将原演奏绑定到 bridge。此时 intro 的替代者才作为新的候选出现。用 `:freeze soften` 可以只保留 bridge 与 outro。

## 实验边界

- 会话 `nixscore-rules-2` 在每个成员的 `transform.family` 记录同一组条件和新成员的默认复核方式。已有手工记录保留原绑定方式。固定选区与纯手工会话继续使用原格式。
- 每次接纳全部新增成员，暂不持久化单项排除。`:drop N` 也会删除该条手工修改，仍符合条件的音以后会再次成为候选。删除最后一条成员记录会一起删除查询。空谱用 CLI 查看和清理。
- 无实际声音差异时可用 `refresh` 查看或保存数据。此时 `--listen` 无法生成差分试听页。

[选区与音频测试](../../experiments/nixscore/tests/test_families.py)和[终端测试](../../experiments/terminal/test_project_ui.py)随 `experiments/nixscore/verify.sh` 运行。上例 15 个音复用 14 个，复用与独立渲染逐样本一致。回读 44.1 kHz 双声道 24 位 WAV，差分误差在一个量化单位内，目标音发声区间外为零。

本轮执行 `experiments/nixscore/verify.sh --assets`，通过 102 项 Nix 断言、68 项工程测试、21 项终端测试、Node 试听页模拟和三份本地 MIDI 共 56,108 条消息核查。按文档复跑的 old.json、full.json、试听页和三个 WAV 与首次生成的文件逐字节一致。另用 `node "$p/tests/listen.cjs" "$d/listen" keys/pre/c/pulses/hit-4 velocity` 检查新试听页的目标、内嵌音频、循环与切换。未向声卡输出。
