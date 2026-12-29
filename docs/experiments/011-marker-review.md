# 第十一阶段 · 第二小节第四拍消失后，降速点去哪儿？

2026-12-29。接续[普通工程时间轴](010-project-timeline.md)。[时间轴手册](../manual/timeline.md)列出终端和 CLI 操作。以下实验用 ChatGPT（Codex）编写的《Sketch · Time》比较三种编辑意图。

## 11.1 先制造一个冲突

在仓库根目录运行。先将原来位于第三小节开头的速度标记 `slow` 改到第二小节第四拍。再从第二小节起改为 3/4。最后一条命令预期退出码为 1，报告 `missing-beat`，保留原会话。

```sh
cli=experiments/nixscore/workbench.py
project=experiments/nixscore/examples/timeline/project.nix
outdir=$(mktemp -d)
python -B "$cli" "$project" timeline --draft - --save "$outdir/before.json" <<'JSON'
{"tempos":{"slow":{"position":{"bar":2,"beat":4},"bpm":60}}}
JSON
printf '%s\n' '{"meters":{"turn":{"bar":2,"denominator":4,"groups":[1,1,1]}}}' > "$outdir/turn.json"
python -B "$cli" "$project" --session "$outdir/before.json" timeline --draft "$outdir/turn.json"
```

用同一份草稿分别选择修复方案。省略 `--save` 可以先看光标秒数、标记和音符变化。

```sh
for choice in fixed group next; do
  printf '{"tempos":{"slow":"%s"}}\n' "$choice" |
    python -B "$cli" "$project" --session "$outdir/before.json" timeline \
      --cursor 8 --draft "$outdir/turn.json" --repair - --save "$outdir/$choice.json"
done
```

| 选择 | 换拍后的降速位置 q | 到达 q=8 的秒数 | 再撤去拍号标记后降速位置 q |
| --- | ---: | ---: | ---: |
| fixed，固定原位置 | 7 | 4.5 | 7 |
| group，跟随第二小节第三组 | 6 | 5 | 6 |
| next，跟随第三小节 | 7 | 4.5 | 8 |

[拍号与速度检查](../../experiments/nixscore/timeline.nix)在草稿失效时仍能用新拍号表计算组首与下一小节的位置。[共享适配层](../../experiments/nixscore/timeline.py)从已加载的旧谱取固定位置。会话只记录定义和选择依据。若从磁盘重开时旧谱已经丢失，不会从新谱反推原位置。

## 11.2 终端选择和试听

```sh
python -B experiments/terminal/studio.py --project "$project" --session "$outdir/before.json"
```

先调低音量。输入 `:seek 8` 和 `:meter 3/4 at bar 2 as turn`。按 → 选择 fixed，Enter 预览。按 Esc 回到选择，再按 → 改成 group，Enter 后按 a、b 比较跨越降速点的长音。B 版从 q=6 开始降速，到 q=8 时已经比 A 版多走了半秒。Enter 提交，u 撤销整次修改。

点击 BPM 行的 slow 或在 `:timeline` 中选中它，按 f 固定 q，再按 Enter 提交。重新换拍时不会再依赖第四组。也可以拖动速度标记，检查草稿中的拍组与偏移。用 `:q!` 退出本次临时试改。

## 11.3 重新生成与复核

[会话复核](../../experiments/nixscore/timeline-session.nix)同时给出原定义、当前定义、已保存的修改。重开失败时，基于未修改的新工程重建草稿，逐项选择保留工程现值、重放修改或改指。改指不占用已有修改的目标。重新求值先验证新工程快照，再检查整张时间轴、依赖拍号的生成乐谱、单音编辑和力度规则。旧数据不能直接交给播放或渲染。

原工程自身无法正常加载、标记重合或单音精确绑定失效时仍需先解决相应问题。当前修复面板只处理拍组失效和同名定义冲突。更换工程版本不跨版本复用撤销栈。

## 11.4 文件与增量对照

[工程测试](../../experiments/nixscore/tests/test_marker_review.py)回读三种会话、WAV 和 MIDI。fixed 和 next 的 WAV 各 374850 帧，MIDI 在 tick 3360 降速，两份 WAV 逐字节一致，两份 MIDI 也逐字节一致。group 的 WAV 有 396900 帧，在 tick 2880 降速。[终端测试](../../experiments/terminal/test_timeline_ui.py)覆盖改选、局部 A/B、重载、拖动、定位、组内偏移越界和撤销。

另对四个随附工程依次渲染原会话和三种选择。Sketch、Estuary 与九轨示例都从第二小节第四拍变速，再将第二小节改为 3/4。后两者变速至 115 BPM。Group Pulses 在第二小节第三组改为 90 BPM，再把该小节改为 6/8（3+3）。下表为每版含尾音的总帧数，采样率为 44100 Hz。

| 工程 | 修复后音数 | fixed | group | next |
| --- | ---: | ---: | ---: | ---: |
| Sketch · Time | 12 | 374850 | 396900 | 374850 |
| Group Pulses | 9 | 345733 | 347712 | 341775 |
| Estuary · Enamel | 455 | 1673536 | 1671102 | 1673536 |
| [欢迎来到月面旅行团](../manual/moon-tour.md) | 839 | 710967 | 717229 | 710967 |

带混音图的结果与每块 997 帧的无缓存结果逐样本相同，其余结果与空分轨缓存重算逐样本相同。验证不涉及真实声卡或主观听感。
