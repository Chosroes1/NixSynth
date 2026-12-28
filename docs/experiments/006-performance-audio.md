# 6.4 · 音高、力度和实际导出的文件

2026-12-28。接续[纯 Nix 变换和复核](006-performance.md)。[离线脚本](../../experiments/nixscore/bench_performance.py)分别保存两种顺序的实验会话，从磁盘读回后与工程内直接计算、再次重开逐项核对。运行不需要声卡。

## 先听哪个音

在仓库根目录运行。脚本会创建独立目录，标准输出为 JSON。

```bash
p=experiments/nixscore
d=$(python -B "$p/bench_performance.py" | jq -er .directory)
printf '%s\n' "$d"/{pair,estuary}/listen.html
```

本机本次材料可直接用 `d=out/performance-1mczwkza`。先调低音量，用浏览器打开其中一个 `listen.html`，点击播放。默认从 B 开始，局部循环。按 1 听 A 先升八度，按 2 听 B 先判断是否减轻，按 3 听 B 减 A。页面标出目标音和两条计算路径。也可用 Bash 分别听三份文件。

```bash
mpv --no-config --volume=30 --start=4.6 "$d"/pair/{A,B,B-minus-A}.wav
mpv --no-config --volume=30 --start=27 --end=36 "$d"/estuary/{A,B,B-minus-A}.wav
```

| 例子 | A | B | 适合听什么 |
| --- | --- | --- | --- |
| pair | 64 升到 76 后达到阈值 72，力度变为 0.72 | 64 时没达到阈值，升到 76 时力度仍为 0.90 | 约 5.69 秒尾奏第四下的 E5，和前后音的力度关系 |
| estuary | 74 升到 86 后达到阈值 84，力度约 0.51264 | 74 时未达到阈值，升到 86 时力度仍为 0.6408 | 约 28.56 秒主旋律的 D6，随后回声是否可辨 |
| masked | pair 最后手调 0.50 | pair 最后手调 0.50 | MIDI 和 WAV 两两相同，只有路径不同。未生成静音差分或试听页 |

每组 A、B 和差分共用增益，不能用短例与多轨工程之间的响度比较音色。已用 Node 模拟时钟检查两页内嵌的 WAV、计算顺序、播放切换、循环和定位。尚未用真实声卡或人耳判断听感。

## 结果核查

- 44.1 kHz、双声道、24 位 PCM，固定种子 712。实际 WAV 回读检查帧数、格式、有限值、削波和差分。量化后 B 减 A 与差分文件最多差一个量化单位。两次独立生成的 6 份 JSON 会话、6 份 MIDI 和 8 份 WAV 逐字节一致。
- 短例共 294,000 帧，只有交集中的一个音不同，复用 14/15 个音。两版与全量渲染逐样本相等。目标音从第 251,125 帧开始，松键和尾部终点分别为 254,188、267,418 帧。差分只在该范围内出现。末尾手调的对照复用 15/15 个音，分轨无需再合成。
- [多轨工程](../../experiments/nixscore/examples/performance/estuary.nix)里一条规则只移调一个音，另一条在 76 个 lead 音上判断音高。换序只改变目标力度。分轨复用 450/455 个音，变化窗口内 5 个音重算。两版均与独立的无缓存 997 帧分块渲染逐样本相等。输出 1,811,643 帧，峰值约 0.233。目标音尾部在第 1,317,136 帧结束，反馈让浮点差分延续到第 1,564,660 帧。非零样本不代表人耳一定听得到。
- 两组 MIDI 回读均只有一条 note-on 的力度发生变化。短例在第 4,920 tick 的 E5 为 91 → 114，多轨工程在第 23,760 tick 的 D6 为 65 → 81。另有独立测试只切换移调旁通，核对按键和松键一起从 64 改到 76，缓存重算原因只含音高。小数音高 76.5 可在离线乐器中发声，当前整数 MIDI 导出会报错。
- [独立 Python 对照](../../experiments/nixscore/tests/test_performance.py)用种子 612 生成 100 组步骤和成员组合，逐项验证 Nix 的输入、写入字段、输出和旁通。跨组的冲突结果不能交给音频渲染器、分轨缓存或 MIDI 导出器。

## 把数据会话接回普通工程

从项目根目录运行。先按上文设置 `d`。A 由工程内的规则直接生成。下面另建一个目录，将 B 的数据与相同的基础谱、可信函数表组合，再用现有工程入口渲染。成功时 `cmp` 没有输出。

```bash
p=experiments/nixscore
t=$(mktemp -d out/performance-reopen-XXXXXX)
cp "$d/estuary/B.json" "$t/B.json"
cat > "$t/play.nix" <<'NIX'
{ lib }:
let
  p = ../../experiments/nixscore;
  base = import (p + "/examples/estuary/production.nix") { inherit lib; };
  catalog = import (p + "/examples/performance/functions.nix");
  session = builtins.fromJSON (builtins.readFile ./B.json);
  take = (import (p + "/performance-session.nix")).reopen {
    project = base;
    inherit catalog session;
  };
in base // { id = "estuary-performance-B"; score = take.score; }
NIX
python -B "$p/workbench.py" "$t/play.nix" trace lead/home/1/curve/land | jq '.steps[-2:]'
python -B "$p/workbench.py" "$t/play.nix" render "$t/B.wav"
cmp "$d/estuary/B.wav" "$t/B.wav"
python -B "$p/workbench.py" "$p/examples/performance/estuary.nix" render "$t/A.wav"
cmp "$d/estuary/A.wav" "$t/A.wav"
```

两次 `cmp` 均通过。可用 `python -B experiments/terminal/studio.py --project "$t/play.nix"` 打开 B。两条变换保存在工程的 `steps` 里。终端继续编辑的是变换后的乐谱。例如此时降八度只改变音高，不会重新执行工程里的力度函数。切勿把 `performance-study-1` 传给旧入口的 `--session`。

## 本地 MIDI 验证

```sh
python -B experiments/nixscore/check_performance_midi.py
```

独立的[导入对照](../../experiments/nixscore/examples/performance/midi.nix)使用原有 PPQ 导入器，按原轨道、消息序号和 FIFO 配对结果区分重叠事件。原导入层按 MIDI 保存整数力度。只有已配对的正时值音符进入归一化步骤，除以 127 后传给规则。两版均只选输入谱上 60 至 71 的音。A 先升八度再按阈值 72 减轻，B 先判断再升八度。最后两版都降回原音高，避免引入新的同音重叠。三个步骤必须选中完全相同的成员。若有重叠，另对首个可用的重叠目标指定相同的手调值。将归一化力度还原为整数时会四舍五入，正值最小保留 1，避免被解释为松键。本例不生成零力度。

| 本地素材 | 消息 | 配对音 | 选中 | A 相对原文件变化 | B 相对原文件变化 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ラストオカルティズム | 14,556 | 7,030 | 956 | 957 | 1 |
| 不可能弾幕には反則を | 14,803 | 6,966 | 1,274 | 1,274 | 0 |
| 月面ツアーへようこそ | 26,749 | 12,636 | 2,747 | 2,748 | 1 |

[检查程序](../../experiments/nixscore/check_performance_midi.py)只在内存里重新编码和回读，按原始消息顺序独立推算预期值。逐条对照每个字段和时间，并验证全部采样帧位置。未修改素材。配对约定不能证明原演奏者如何分配同音的松键。公开测试另含 1 到 127 的全部正力度、选区上下边界、同刻同音、松键力度、零时值、端口及特殊消息。

## 求值代价

Nix 2.36.1、Python 3.14.10、NumPy 2.5.5、SoundFile 0.14.0。本机以《Estuary》A 为输入，每种情形 5 次，轮换顺序。耗时含新进程启动、Nix 求值与 JSON 交换，不含声音渲染。下表为紧凑编码的输出大小和耗时中位数。磁盘上的输入会话另有 25,946 字节。

| 返回内容 | 字节 | 工程内 | 重开会话 |
| --- | ---: | ---: | ---: |
| 全谱音高、力度与问题 | 13,619 | 86.40 ms | 95.53 ms |
| 再给一个目标的路径 | 14,112 | 76.86 ms | 92.50 ms |
| 再给全谱的路径 | 71,167 | 88.49 ms | 99.31 ms |

单目标路径相对基础数据只增加 493 字节。完整路径的输出约为单目标方式的五倍。单目标和全量路径中的同一项一致。计时有波动，暂不由此推断哪种方式求值更快。
