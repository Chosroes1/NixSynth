# NixSynth

NixSynth 是一个运行在 Linux 上的声明式合成器和终端乐谱编辑器。工程用 Nix 定义乐谱、乐器和混音，Python 负责合成声音、播放和文件交换。项目目前处于实验阶段，工程与会话格式仍可能变化。

## 功能

- **写谱与编曲**　用函数生成音符、和弦和节奏，组合多轨乐句，进行重复、移调和时值变换。可用[音高与调律实验](docs/manual/tuning.md)写微分音、等分律、纯律和自定义音阶并导出 WAV。
- **合成与混音**　使用拨弦、簧片和打击乐，定义单周期波形，组合振荡器、包络、滤波和延迟，按拍位控制总线增益。
- **编辑与试听**　在终端查看卷帘和音符来源，独听或静音轨道。可[按音分编辑、试听滑音与颤音](docs/manual/pitch.md)。局部修改可单独保存，同一乐句的其他实例保持原样。
- **演奏法**　可为单个音写[强弱曲线和连奏](docs/manual/expression.md)，在轨道上安排延音踏板，检查松键与尾音。
- **多音编辑**　[预览和弦转位、移调或乐句移位](docs/manual/batch.md)，一次撤销整组操作。改谱重开时可复核固定成员和生成来源。
- **检查与导出**　通过命令行检查工程、比较修改，导出 WAV、MIDI 或离线对比试听页。

工程支持固定 BPM，也能[设置渐快渐慢、弱起和中途换拍，修复标记冲突](docs/manual/timeline.md)。终端和默认渲染限 60 秒（含乐器释放时间）。可选[流式 WAV 导出](docs/manual/stream.md)支持最长 20 分钟的工程和指定范围试听。暂不支持录音、实时 MIDI 键盘输入或外部音频插件。

## 使用

准备启用 `nix-command` 的 Nix、Python 3、NumPy、SoundFile 和 libsndfile。终端播放默认使用 mpv，导出 MIDI 另需 Mido。详见[运行环境](docs/manual.md#setup)。

从仓库根目录运行。工程入口是一个 `.nix` 文件。加载工程会执行其中的 Nix 表达式，请使用可信文件。

| 操作 | 命令格式 |
| --- | --- |
| 检查工程 | `python -B experiments/nixscore/workbench.py 工程路径 check` |
| 打开终端编辑器 | `python -B experiments/terminal/studio.py --project 工程路径` |
| 导出音频 | `python -B experiments/nixscore/workbench.py 工程路径 render 新文件.wav` |
| 导出长工程 | `python -B experiments/nixscore/workbench.py 工程路径 render 新文件.wav --stream` |

随附的《欢迎来到月面旅行团》用 [Nix 乐谱](experiments/nixscore/examples/moon-tour/score.nix)定义九轨合奏、重复乐句和两种结尾。可直接打开工程，无需外部 MIDI。

```sh
python -B experiments/terminal/studio.py --project experiments/nixscore/examples/moon-tour/project.nix
```

在终端按空格播放或暂停，按 `?` 查看按键，输入 `:q` 后按 Enter 退出。导出时如需应用已保存的修改，按[会话与导出](docs/manual.md#export)指定 `--session`。

[用户手册](docs/manual.md) · [Nix 乐谱](docs/manual/score.md) · [音色与混音](docs/manual/sound.md) · [终端参考](experiments/terminal/README.md) · [示例工程](experiments/nixscore/examples/)

## 许可证与署名

NixSynth 源代码采用 [GNU General Public License 第 3 版](LICENSE)（`GPL-3.0-only`）。

默认示例[《欢迎来到月面旅行团》](docs/manual/moon-tour.md)是东方 Project 非官方二次创作。原曲由 ZUN 创作，MIDI 由 KR. Palto47 制作。原曲及随附的八小节谱面不适用软件许可证，详见[曲目来源与使用说明](experiments/nixscore/examples/moon-tour/README.md)。

《Brook》《Sketch》《Estuary》《Lanterns》等[原创教学与测试曲](experiments/nixscore/examples/README.md)由 ChatGPT（Codex）为本项目编写。
