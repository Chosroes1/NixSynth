# 17.1 · 只读多音选区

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
