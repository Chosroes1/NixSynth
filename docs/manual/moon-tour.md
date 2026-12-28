# 示例工程 · 欢迎来到月面旅行团

[用户手册](../manual.md) · [工程入口](../../experiments/nixscore/examples/moon-tour/project.nix) · [配器](../../experiments/nixscore/examples/moon-tour/voice.nix) · [署名与使用条件](../../experiments/nixscore/examples/moon-tour/README.md)

本工程是东方 Project 非官方二次创作。原曲《月面ツアーへようこそ》由 ZUN 创作，MIDI 由 KR. Palto47 制作。随附谱面可独立使用，无需完整 MIDI、Mido 或外部音色库。

## 工程数据

| 项目 | 内容 |
| --- | --- |
| 入口 | `experiments/nixscore/examples/moon-tour/project.nix` |
| 谱面 | `notes.json`，按原轨和 MIDI 消息序号保留事件标识 |
| 片段 | 4/4 拍，第 29–36 小节（从 0 编号），原谱第 116 拍起的 32 拍 |
| 速度与时长 | 158 BPM，含尾音约 12.6 秒 |
| 轨道 | 9 条发声轨，共 839 个音。末小节的主旋律在升 F 上持续三拍半 |
| 配器 | `voice.nix` 将原轨道和鼓键映射到拨弦、簧片、合成鼓，使用音符力度和起音时的 CC11 表情值 |

工程的拍位从选段开头重新计数。`lead` 和 `reply` 共用 `brass` 音色定义，`rock` 和 `jazz` 是左右分置的低音轨。原音源的采样、SysEx 初始化、连续控制器曲线及效果链未复现。

通用操作见[工程加载](../manual.md#first-score)、[终端编辑](../manual.md#play)、[会话与导出](../manual.md#export)和[乐器参数](sound.md#pluck)。

## 专用 MIDI 转换器

[moon_tour.py](../../experiments/nixscore/moon_tour.py) 用于从完整 MIDI 重建选段，或按原速度表离线导出全曲。该工具依赖 Mido，适配 KR. Palto47 的 12 轨、480 PPQ、Format 1 版本。完整 MIDI 需自行提供。

```text
python -B experiments/nixscore/moon_tour.py [MIDI路径] [--studio] [--full]
```

| 参数 | 功能 |
| --- | --- |
| MIDI 路径 | 省略时读取 `assets/midi/月面ツアーへようこそ/月面ツアーへようこそ.mid` |
| `--studio` | 在终端打开新生成的八小节工程 |
| `--full` | 另行生成 `full.wav`，按原 MIDI 的三个速度事件渲染全曲 |

每次转换在 `out/moon-tour-…/` 下新建工程及 `preview.wav`，并以 JSON 返回文件路径。全曲包含 12,636 个音，约 4 分 58 秒，开头约 4.6 秒为留白。全曲直接读取源 MIDI，使用固定增益，不应用片段的编辑会话。片段按峰值缩放，二者响度可能不同。
