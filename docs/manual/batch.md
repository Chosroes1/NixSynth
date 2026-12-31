# 固定选区的多音操作

在普通工程中用 `batch` 预览一次转位、移调或移位。选音时先应用当前会话的手调、时间步骤和力度规则。确认后保留这些输入和选中的事件身份。撤销时整组移除，原谱不变。

## 选择与变换

CLI 格式为 `workbench.py 工程 [--session 输入会话] batch 选区 操作`。选区沿用[只读查询](../manual.md#命令行只读选区)，也可重复给出 `--target 地址` 逐个指定成员。显式地址必须全部命中。用 `inspect` 查询地址。

| 操作 | CLI | 终端 | 结果 |
| --- | --- | --- | --- |
| 和弦向上转位 | `--chord 地址 --invert up` | `:batch invert up chord` | 最低音升八度，同音全移。向下用 `down`，最高音降八度 |
| 同源移调 | `--family 地址 --transpose 2` | `:batch transpose 2 family` | 同轨、同原型、同事件名的各次演奏升两个半音，负整数下移 |
| 乐句移位 | `--range 4 6 --shift 1/3` | `:batch shift 1/3 range 4 6` | 起音在 [4, 6) 拍的音一起推迟 1/3 拍，时长保持。提前可用 `--shift=-1/3` |

终端的 `chord`、`family` 以光标所在音为准。`chord` 和 `range` 跨轨。省略范围时用 `m` 或 `:select` 已标记的地址，例如 `:batch transpose -2`。显式指定范围时忽略标记。静音成员也参与计算。转位要求同刻起音，最高与最低相差大于零且小于十二个半音。移位后所有起音须在工程内。连奏、踏板和尾音重新计算，可能影响邻音。

转位按音符的基频判断最高、最低和同音。例如 `36` 和 `lib.tuning.cents 36 0` 的基频完全相等，即使键位换算出现末位误差也会一起移动。两音基频有差别时，即使显示为同一个键，也会分别处理。滑音和颤音不参与基频排序。调律音移调后按原调律表达式检查音域，超界会指出成员地址，整组不生效。

## 试听、保存和撤销

终端预览中按 `a`、`b` 局部对听操作前后，Esc 放弃，Enter 提交。按 `u` 撤销、`r` 重做，`:w` 保存新会话。重开后可用 `:batch` 查看成员，`:unbatch` 移除整组。撤销历史仅在当前进程有效。

CLI 默认只返回候选结果。`applied` 表示整组能否生效。加 `--listen 新目录` 生成操作前后的对比页，只有 `--save 新文件` 才写会话。当前实验格式 `nixscore-batch-study-1` 每份会话只放一组。要继续修改底层音符或规则，先用 `unbatch` 另存原有编辑，再重新选择。旧会话可直接作为输入。

## 改谱后的复核

重载时在**多音操作之前**重新查询，比较成员地址、原型、生成步骤、继承值和生效值。新增匹配会列在 `added`，不会自动加入。手动标记的选区只复核指定地址。即使整组来自 `--family`，它也不会像力度规则那样通过 `refresh` 扩充成员。

成员新增、消失、地址复用、证据改变或上游冲突都会暂停整组。此时 `batch-review` 返回 1，`members` 中的 `saved` 和 `current` 可对照，`changed` 列出具体字段。检查 `trace` 和 `review`，先移除整组并解决底层冲突，然后重新预览所需成员。暂停期间无法试听或导出受影响的会话。无效参数或空选区返回 2。

## 示例 · Paper Fold

[原曲](../../experiments/nixscore/examples/fold.nix)由 ChatGPT（Codex）编写。两遍各四拍。以下从仓库根目录运行，三种操作分别从原谱开始。

```sh
cli=experiments/nixscore/workbench.py
p=experiments/nixscore/examples/fold.nix
mkdir -p out
d=$(mktemp -d out/fold-XXXXXX)
python -B "$cli" "$p" batch --chord keys/b/crease/low --invert up --save "$d/up.json" --listen "$d/listen"
python -B "$cli" "$p" --session "$d/up.json" batch-review
python -B "$cli" "$p" --session "$d/up.json" unbatch --save "$d/base.json"
python -B "$cli" "$p" batch --family keys/a/crease/color --transpose 2
python -B "$cli" "$p" batch --range 4 8 --track air --shift 1/3 --save "$d/late.json"
echo "$d/listen/listen.html"
```

降低音量后打开最后一行给出的文件，按 1、2 对听。前 2.5 秒相同，第二遍第一个和弦的低 D 升到上方，另两个声音不移。按 3 听差分。可比较转位后和弦是否更轻，旋律是否仍清楚。

也可运行 `python -B experiments/terminal/studio.py --project "$p"`，在第一个和弦执行 `:batch invert up chord`。要单独试听移位版，在启动命令末尾加 `--session "$d/late.json"`，按空格播放，注意第二遍旋律比第一遍晚约 0.208 秒进入。
