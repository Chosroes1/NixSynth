# 第十三阶段 · 弱起、短小节与重音分组

2026-12-30，13.1–13.3 可选实验。用法见[时间轴手册](../manual/timeline.md)。下列编号、截断和嵌套方式仍待讨论。

运行原创示例 [Cut and Count](../../experiments/nixscore/examples/timeline/accents.nix)（ChatGPT（Codex）编写）。

```sh
p=experiments/nixscore/examples/timeline/accents.nix
python -B experiments/nixscore/workbench.py "$p" timeline
python -B experiments/terminal/studio.py --project "$p"
```

| 小节 | 开始 q | 生成结果 |
| --- | --- | --- |
| 0 | 0 | 只保留 4/4 的第 4 拍 |
| 1 | 1 | 在第 2 拍中途截断，实际长 3/2 |
| 2 | 5/2 | 从固定位置改为 3/4 |
| 3、4 | 11/2、7 | 6/8，先保留一组，再恢复两组 |
| 5 | 10 | 7/8 分为 2+2+3 |
| 6 | 27/2 | 11/8 分为 (3+2)+(3+3)，四个音依次位于 27/2、15、16、35/2 |
| 7、8 | 19、22 | 3/4 与 2/4 交替，曲末在 47/2 截止 |

输入 `:meter 7/8 3+2+2 at bar 5`。两次起音各推迟 1/2 个四分音符，第六小节仍在原位。按 Esc 取消，再试 `:meter 6/8 3+3 at bar 3 short 1 as brief`，第四小节起点移至 13/2。按 Enter 确认后用 `:seek bar 4` 定位，按 `u` 撤销。

[拍号表](../../experiments/nixscore/meter.nix)将按小节和按 q 排序的标记合并，每次只推算下一处边界。小节内换拍直接开启下一小节，恰好落在小节线时沿用该线。若这会让两个标记占用同一小节，报告 `duplicate-meter`。若固定点切入显式短小节或弱起，报告 `partial-overlap`。这两类歧义需调整原标记。拍组或偏移失效仍走时间标记修复。重音由生成器选择，时间轴不会给普通音符自动加重音。

[Nix 验证](../../experiments/nixscore/tests/meter.nix)覆盖有理数往返、裁切、嵌套和冲突。[工程验证](../../experiments/nixscore/tests/test_meter.py)另查定位、局部修改、会话重开和实际导出。终端测试用模拟播放。按小节编号和拍组路径生成的地址在重新编号后可能指向不同音乐内容，若需保留原音的依据，选精确绑定并复核冲突。全曲仍共用一条拍号表。

本批在开发目录通过默认 `experiments/nixscore/verify.sh`，含 430 项 Nix 断言、166 项工程测试、66 项终端测试及 Node 页面模拟。另对第五小节改为 3+2+2 的示例执行离线 A/B 页面模拟，播放、循环、跳转和切换均通过。未测真实声卡或主观听感。
