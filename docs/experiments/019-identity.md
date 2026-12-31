# 019.4 · 给一个音补名，保留第二遍的修改

[两遍 Kite](../../experiments/nixscore/examples/handwriting/anchors.nix) 是 ChatGPT（Codex）编写的原创练习。第一小节的 C5 在第二遍升高五个半音，成为 F5。这次只把第二遍的 F5 弹轻，然后试着给它改名、移动和换音高。

这是可选实验。由 [`identity.nix`](../../experiments/nixscore/examples/handwriting/identity.nix) 提供的 `line` 产生实验音符。原生 `lib.line` 及[第一轮简写](019-handwriting.md)继续使用原来的匹配和声音规则。

## 在 Vim 里写

```nix
inherit (import ./identity.nix lib) project line note;
```

初稿可以写 `(note C5 1)`。决定追踪这个音时改成 `(lib.note "crest" C5 1)`，其他音照旧。一个名字可以在多次演奏中出现，放置路径区分具体哪一遍。

| 改谱动作 | 普通模式 `follow` | 严格模式 `exact` |
| --- | --- | --- |
| 无名音仍在原步号，继承值变化 | 暂停，报告 `needs-review` | 暂停，报告 `changed-snapshot` |
| 具名音的放置路径、乐句名和事件名不变，移动或换音高 | 原修改跟随，仍要通过音域等检查 | 继承值变化时暂停 |
| 给无名音补名或给具名音改名，旧地址消失 | 两种模式均报告 `missing-target`，列出可能的新目标 | 由作者确认新目标 |
| 删除具名音或改变放置路径 | 找不到原目标时暂停 | 同左 |

复核补名或改名时，只查同一次放置、同一乐句、同一起音的音符。去掉命名和本实验的噪声字段后，继承值还得相同。找到一个候选也需要确认。改名同时移位或改音高时，可能没有候选。可以用 `inspect` 找到新地址，再决定是否重新绑定。不要把候选当作身份凭证。

## 重现一次改名

在仓库根目录执行。下面的命令在新目录工作，旧会话始终可以重新打开。

```sh
cli=experiments/nixscore/workbench.py
src=experiments/nixscore/examples/handwriting
mkdir -p out
d=$(mktemp -d out/identity-XXXXXX)
cp "$src/write.nix" "$src/identity.nix" "$src/anchors.nix" "$d/"
p="$d/anchors.nix"
python -B "$cli" "$p" select --identity named
python -B "$cli" "$p" render "$d/original.wav"
python -B "$cli" "$p" edit lead/b/arc/crest --velocity .31 --save "$d/follow.json"
python -B "$cli" "$p" --session "$d/follow.json" render "$d/edited.wav"
mpv --no-config --volume=30 "$d/original.wav" "$d/edited.wav"
vim "$p"
```

两个地址分别是 `lead/a/arc/crest` 和 `lead/b/arc/crest`。第一个音保持原力度 0.7。在约 3.33 秒处听第二遍的高音，第二个文件里它的力度降到 0.31。

在 Vim 中只把 `"crest"` 改成 `"peak"` 并保存。复核命令会以状态码 1 退出，表示有待处理的冲突。返回的 `effective` 为 `null`，`destinations` 只有 `lead/b/arc/peak`。

```sh
python -B "$cli" "$p" --session "$d/follow.json" review
```

核对这个地址后执行下面的命令。`retarget` 另存会话，随后 `cmp` 应无输出。通过显式确认恢复修改后，两次导出的 WAV 逐字节一致。

```sh
python -B "$cli" "$p" --session "$d/follow.json" retarget lead/b/arc/crest lead/b/arc/peak --save "$d/fixed.json"
python -B "$cli" "$p" --session "$d/fixed.json" render "$d/renamed.wav"
cmp "$d/edited.wav" "$d/renamed.wav"
```

若想比较跟随与严格模式，先保留当前文件里的 `"peak"`，再执行下列两条命令。

```sh
python -B "$cli" "$p" edit lead/b/arc/peak --mode exact --velocity .31 --save "$d/exact.json"
vim "$p"
```

在 `(note D4 1)` 后添加 `(lib.rest eighth)`，再把 `(lib.note "peak" C5 1)` 改成 `(lib.note "peak" A4 1)`。两遍都多了半拍，第二遍的目标从第 6 拍移到第 7 拍，音高从 F5 变成 D5。普通模式下力度仍为 0.31，严格模式下要求复核。

```sh
python -B "$cli" "$p" --session "$d/fixed.json" review
python -B "$cli" "$p" --session "$d/exact.json" review
```

## 同刻同音与声音复现

两个完全相同的声部需要保留先后顺序。Nix 的属性集按名字枚举，给一声部改名可能交换它们的噪声。这个实验仅在无法区分声部时要求显式次序。从 `identity.nix` 一并引入 `chord`，把原来的单音替换成下面的写法即可。

```nix
(chord [ [ "crest" C5 ] [ "twin" C5 ] ] 1)
```

两个音同时起奏，名字分别指向两个可独立编辑的事件。若改名后两个音都符合旧快照，复核会列出两个候选。普通音高不同的和弦仍可写 `(lib.chord { low = D4; high = A4; } 1)`。

在这个实验中，起音噪声取决于全局种子、放置路径、乐句名、原型内有理数拍位和同刻声部序号。编辑地址里的事件名不再参与。声部次序也用于维持混音累加顺序。缓存使用相同的噪声依据。只改事件名可以复用声音，改变噪声依据或实际音高会重新合成。

## 已知边界

- 无名音的步号仍是临时地址。如果用完全相同的音替换原音，地址和快照都没变，系统无法判断作者意图。普通模式会信任仍在同一路径的同名音，复用旧名字需要谨慎。
- 对比改名前后应始终使用同一个实验入口。将旧谱切换到实验入口会改变噪声依据。改变原型内拍位、放置路径、乐句名、同刻声部次序也可能改变起音。普通属性集和弦按音符值排序，需要固定声部次序时可用上面的列表。
- 此处验证了单音修改。整组选区、显式 `occurrence`、生成器自身的身份规则仍有各自的约束。实验不会覆盖已有的身份字段，也不自动改写 Nix 源文件。

见[实验测试](../../experiments/nixscore/tests/test_handwriting.py)、[复核规则](../../experiments/nixscore/review.nix)和[声音输入](../../experiments/nixscore/pluck.py)。
