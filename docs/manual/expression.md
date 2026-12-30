# 逐音强弱、连奏和踏板

普通工程可用 `lib.touch` 声明每个音的强弱曲线、按键比例和连奏声部，用轨道的 `sustainPedal` 声明踏板。这些是可选实验。原工程省略它们时，松键仍在起音加时长处，随后进入乐器释放段。

## 写谱

在 `lib.project` 的一个轨道里可以这样写。

```nix
{
  instrument = lib.instrument "reed" { decay = 4; release = 0.25; };
  sustainPedal = [ [ 1 3 ] ];
  score = lib.line "breath" [
    (lib.note "start" {
      pitch = 62;
      touch = lib.touch {
        legato = "top";
        gain = [ [ 0 0.2 ] [ 0.6 1 ] [ 1 0.7 ] ];
      };
    } 1)
    (lib.note "end" {
      pitch = 67;
      touch = lib.touch { legato = "top"; hold = lib.time.fraction 1 2; };
    } 2)
  ];
}
```

第一音从两成振幅渐强再回落，第二音接上时第一音多按 1/12 拍。第二音占两拍，实际按一拍。两音都在踏板踩下期间松键，到第 3 拍一起进入 0.25 秒的释放段。所有拍位以四分音符为 1，从 0 开始。

- **强弱**　`gain` 可省略或设为 `null`。每个点是时间比例和线性振幅倍率，都在 0–1 内。需要 2–128 点，位置从 0 严格递增到 1。比例按起音到实际松键的物理时间算，点间线性插值。与 `velocity`、乐器包络相乘。改变曲线不会改变力度规则的输入。可叠加[音高曲线](pitch.md)，两条曲线和颤音在松键后保持最后的值。
- **按键比例**　`hold` 默认 1，接受正整数或正有理数。用编辑后的 `duration` 乘以它得到初步按键时长。拉伸乐句时随时长一起变化。卷帘上的长度、`g` 输入的时长和 `k` 锁定的终点仍是谱面值。修改起音并锁住谱面终点时，实际松键可能移动。
- **连奏**　同轨、同一非空 `legato` 名称的音按起音排序。前一键仍按着或恰好松开时，至少保留 1/12 拍重叠，新增的目标重叠最多取后音初步按键时长的一半，原本更长的按键不缩短。后音在最多 35 毫秒内平滑进入，拨弦和簧片还会去掉起音噪声。各音独立发声，保留自己的音高和相位。想连到休止后的音时请显式延长前音的按键。
- **复音和重触**　未命名的音不参与连奏。同一声部同时起几个音时，整组前后都断开连接。静音、零力度、全零强弱曲线的音跳过。相同键位重触会产生独立声音，踏板下已有的声音继续衰减。分开命名同轨的不同旋律线可以避免误接。
- **踏板**　`sustainPedal` 是按时间升序排列的非空列表。每对给出绝对踩下与抬起拍位，必须非负，先踩后抬，两段之间要有间隔。用整数或 `lib.time.fraction`。不踩时省略字段。踩下同刻松键会被延长，抬起同刻松键立即进入释放段。踏板只推迟释放，乐器自身的衰减继续运行。踏板不会接起已松开的键，也不会触发连奏。

用 `inspect` 查看所有事件，或 `trace 地址` 查看单音。启用实验的音带有 `playing`。以下各项都从工程起点计。

| 字段 | 含义 |
| --- | --- |
| `scoreOff` | 谱面终点，等于 `at + duration` |
| `keyOff` | 计入按键比例和连奏的实际松键拍位 |
| `pedalUp` | 延长此音的踏板抬起拍位，未被延长时为 `null` |
| `releaseAt` | 乐器开始释放的拍位，等于 `pedalUp` 或 `keyOff` |
| `frames` | 起音、松键、开始释放、单音结束的绝对帧号。最后的 `end` 为右开边界，混音效果尾声另计 |
| `legatoFrom`、`legatoTo` | 实际连接的前后音引用，仅在连接成立时出现 |

## 单音编辑与试听

普通工程按 `i`、`t`，单独输入 `gain=0:1,0.5:0.15,1:1`，按 Enter 预览。用 `a`、`b` 对听，再按 Enter 确认或 Esc 取消。用 `gain=off` 固定关闭，`gain=inherit` 恢复继承。宽屏侧栏的 Gain 显示曲线轮廓，`key↑` 和 `rel` 分别显示实际松键和开始释放的拍位。按键比例、声部和踏板在 Nix 中修改，试改请先复制工程。

含局部强弱曲线的会话用 `nixscore-touch-study-1`，仅覆盖该音的整条曲线。支持同时保存原有时间步骤、时间轴、音高和力度规则。默认跟随原谱的按键比例和声部，`--mode exact` 复核继承快照。移动相邻事件时连奏会重新计算。用 `trace` 核对实际连接。

[After Rain](../../experiments/nixscore/examples/touch/project.nix) 由 ChatGPT（Codex）原创。从仓库根目录运行，先调低音量。

```sh
cli=experiments/nixscore/workbench.py
p=experiments/nixscore/examples/touch
mkdir -p out
d=$(mktemp -d out/touch-XXXXXX)
python -B "$cli" "$p/plain.nix" render "$d/plain.wav"
python -B "$cli" "$p/project.nix" render "$d/project.wav"
python -B "$cli" "$p/project.nix" trace keys/drops/left
python -B "$cli" "$p/project.nix" edit wind/air/rise --gain-curve 0:1,0.5:0.15,1:1 --save "$d/edit.json"
python -B "$cli" "$p/project.nix" --session "$d/edit.json" listen "$d/listen"
mpv --no-config --volume=30 "$d/plain.wav" "$d/project.wav"
```

两版保持相同混音增益。开头 1.5 秒听上滑音的强弱，第二版在 0.75 秒附近达到曲线峰值。1.5–4.5 秒留意第二、第三个起音是否更柔和。5.5 秒起听三个短音，第二版末音重触后前两音仍在响，约 9 秒一起进入释放。可在浏览器打开 `$d/listen/listen.html` 用 1、2、3 单独比较首音曲线、反向起伏和差分。判断渐强是否遮住了上滑，连奏处是否太拥挤，以及踏板抬起是否过晚。

## MIDI 交换

```sh
python -B "$cli" "$p/pedal.nix" midi "$d/pedal.mid" --bend
```

[交换版本](../../experiments/nixscore/examples/touch/pedal.nix)保留短按和踏板，在另一轨用 `--bend` 近似上滑。以实际松键写 Note Off，以 CC64 的 127 和 0 写踩下和抬起。相同 tick 依次处理踏板、松键、重触。报告的 `sustainCC64` 列出每轨消息。原谱时长、按键比例和声音尾部不能从这些消息完整恢复，接收端如何处理同键重触也可能不同。

- 起音、实际松键、踏板边界均须落在 480 PPQ 网格。同通道相同键位在松键前再次起音会报错。
- 含逐音强弱或具名连奏的可听音会阻止导出。通道弯音会改变踏板保留的声音，因此同轨弯音与踏板组合也会报错。第 10 通道暂不导出踏板。需要保留音响时使用 WAV。

[实验和验证](../experiments/016-expression.md) · [手册首页](../manual.md)
