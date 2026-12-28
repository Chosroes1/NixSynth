# 10 · 同一个函数作用于单音和总线

2026-12-28。用[Porcelain](../../experiments/nixscore/examples/porcelain.nix)给原来的 Sketch 换上一个乐器，再把同一种波形塑形方法接到整条返回总线上。乐谱、音符地址、选区工具和力度规则仍来自 Sketch。

## 一个组件的两种用法

[Enamel](../../experiments/nixscore/dsp/enamel.nix)接收普通 Nix 函数，示例用 `x: 1.5 * x - 0.5 * x * x * x`。沿用 `lib.transfer` 在 [-1,1] 等距离取 65 个点。[声音计算](../../experiments/nixscore/graph.py)在相邻点之间插值，超出范围时取端点。表长必须是 3 到 257 之间的奇数，输出在 [-1,1]，零输入必须得到零。最后一条保证没有输入的总线能保持静音。

| 工程用法 | 展开结果 | 状态范围 |
|---|---|---|
| `enamel.voice { pan = -0.46; }` | 替换 Glass 音色图中的饱和算子，保留振荡器、包络、平滑和左右延迟 | 每个音单独初始化，按乐器释放时间结束 |
| `enamel.insert args.gain "wet" "colour"` | 生成 `wet.shape` 和 `wet.trim` 两个串联节点 | 处理已经混合的双声道，沿用其输入上游的反馈 |

[串联助手](../../experiments/nixscore/dsp/bus.nix)按列表顺序把每个节点的输出名交给下一个函数。同一条链可用不同前缀实例化。链内重复的标识会报错。不同链用 Nix 的 `//` 合并时，仍由作者保证前缀互不冲突，显式覆盖可替换其中一个节点。

通过 Nix 函数可以复用组合、参数和传递曲线。宿主当前只执行已实现且通过检查的算子。若要引入全新的逐采样算法，仍需扩展执行器。这轮没有定义第三方插件格式或统一单音乐器与总线的生命周期。

## 实验入口

```sh
p=experiments/nixscore
python -B "$p/workbench.py" "$p/examples/porcelain.nix" inspect | jq '.mix.order'
python -B experiments/terminal/bench_blocks.py --project "$p/examples/porcelain.nix" --block 997
```

单条发送延迟约半拍，返回音量从 0.05 升至 0.42 再降到 0.15。要比较尾音，先听第一遍和第二遍之间的间隙，再听最后一次高音的重复。没有真人听测结论。

[组合测试](../../experiments/nixscore/tests/composition.nix)和[工程测试](../../experiments/nixscore/tests/test_production.py)检查函数展开、前缀隔离、曲线表、干声与返回相加和导出一致性。下一步见[工程混音与增量渲染](011-project-mix.md)。
