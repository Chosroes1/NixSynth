# 09 · 在拍点之间控制效果器

2026-12-28。[《Estuary》的自动化版本](../../experiments/nixscore/examples/estuary/tide.nix)使用[反馈版本](008-feedback.md)的同一条发送。让回声的返回增益逐渐变化，饱和强度只在乐段边界切换。

```nix
wet = linear [ (point 0 0.06) (point { num = 49; den = 3; } 0.15)
               (point 32 0.35) (point 48 0.24) (point 64 0.12) ];
colour = hold [ (point 0 1.0) (point 32 1.8) (point 48 1.25) ];
```

`gain wet "colour"` 控制返回的大小。这个参数在反馈线之后，调低它不会擦除已经积累的回声。`drive colour "send"` 控制进入饱和计算的倍数。选择阶梯切换会在切换点产生突变，实际使用时可以把相邻两个点放在很近的拍位并改用线性变化。

## 时间和取值

- [Nix 助手](../../experiments/nixscore/dsp/bus.nix)复用乐谱的有理数拍位。每个控制点独立换算绝对帧，使用与音符一致的取整规则。第一个点以前保持首值，末点以后保持末值。
- `linear` 在相邻点之间按线性振幅插值。`hold` 保持前一个值，直到新点所在的那一帧开始使用新值。两者都根据块的绝对起始帧求值，跳转、预热、局部重算不会使曲线从头开始。
- 本轮允许在总线 `gain` 和 `drive` 的 `amount` 上传入固定数或曲线。每条曲线有 1 至 4096 个点，值域为 [0,16]。负拍位、逆序、重复、取整后挤在同一帧的点都会报错。暂时沿用工程的固定 BPM。编辑曲线需要重新载入工程，总线整体重建。

## 检查

```sh
python -B experiments/terminal/bench_blocks.py --block 997 \
  --mix experiments/nixscore/examples/estuary/tide.nix | jq '{frames: .mix.automationFrames, seek, verifiedWav}'
```

104 BPM 下，返回增益的五个绝对帧为 0、415558、814154、1221231 和 1628308。饱和变化落在 0、814154 和 1221231 帧。用与第 08 轮相同的编辑会话复跑，分块与整曲结果一致，跳转的一秒也与整曲切片逐样本相等。本机从头计算 1412.14 ms，恢复状态后 140.96 ms。两者都不含真实设备延迟。

[测试](../../experiments/nixscore/tests/test_automation.py)另外使用全为 1 的双声道输入直接核对控制曲线，覆盖三连音位置、点的前后、非整块起点与分轨切片。下一步见[乐器与效果组合](010-components.md)。
