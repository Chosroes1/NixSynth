# 04 · 改完一个音，多久能听到这一处？

2026-12-27。接续[第三阶段增量试听](003-incremental-preview.md)。下文保留起步测量和原计划。进展见 [4.1–4.2 · 位置反馈和连续切换](004-terminal-latency.md)和 [4.3–4.4 · 局部试听与完成通知](004-local-audition.md)。

本轮编辑实验已结束。用户实际操作后确认现有编辑能够满足需要。更好的交互方式留到整体框架搭好后再讨论。接下来保留按键和乐谱语义，独立试验[常驻音频输出](005-resident-output.md)。

## 想完成的一次创作

在《Estuary》尾段把主旋律的一个音调轻，马上对听修改前后。两版从同一拍进入，能听到之前延续下来的声音和目标音的尾音。连续切换几次，最后选中的版本应当播出。取消预览能回到原来的位置，提交后一次撤销能恢复原谱。

再用[力度规则](003-rule-order.md)对比尾奏的 0.5 和 0.4。用 `:why` 和 CLI 的 `velocityPath` 核实听到的版本。第三阶段已能解释这两个结果的来源，也能复用未改动的声音。第四阶段建议把两项能力用在同一次局部试听上。

## 接手时测到了什么

运行 `experiments/nixscore/verify.sh --assets`，102 项 Nix 断言、79 项工程测试、23 项终端测试、Node 试听页模拟和三份 MIDI 共 56,108 条消息核查通过。使用空音频输出，未做真人听测。

[原基准](003-incremental-preview.md)复跑命令如下。

```sh
python -B experiments/terminal/bench_stems.py | jq '{medians, identicalWav}'
```

《Estuary》五轮中位数为更新乐谱 78.35 ms、空缓存准备 1643.66 ms、修改一音后准备 67.25 ms、原样重播准备 6.45 ms。修改时复用 7 轨，主旋律重算 5 个音。五轮增量 WAV 均与各自完整渲染逐字节一致。

另用文末探针走 [Study](../../experiments/terminal/model.py) 和 [Transport](../../experiments/terminal/transport.py) 的后台播放路径。每组五次，单位为毫秒，均取中位数。

| 模拟检查间隔 | 调整力度并提交 | 后台准备 WAV | 请求播放到 PLAY | 请求播放到观察到位置超过第 49 拍 |
| --- | ---: | ---: | ---: | ---: |
| 50 ms | 149.44 | 124.85 | 151.57 | 352.23 |
| 5 ms | 151.16 | 123.16 | 127.14 | 303.74 |

后两列从同一次播放请求起算，已包含等待 WAV 的时间。编辑单独计时。两次基准运行条件和调用路径有差异，不能把准备耗时的差值直接归给线程调度。

[终端主循环](../../experiments/terminal/terminal_io.py)在播放活跃且没有新输入时最多等待 50 ms 再检查。当前 `PLAY` 表示已创建 mpv 进程，位置由程序读取 mpv 的状态输出后更新。探针用定时调用模拟检查，未经过终端输入和绘制。位置变化还受播放器上报频率影响，无法推断扬声器何时出声。缩短检查间隔也会增加唤醒次数，先保留原设置。

## 建议的实验顺序

### 4.1 · 找到等待发生在哪里

沿用同一首曲子和同一个音，分别测首次播放、单音修改、原样重播和 A/B 连续切换。先记录按键被处理、复核结束、界面更新、任务入队、后台开始、WAV 就绪、主循环取走结果、播放器启动和首次有效位置回报。把编辑到界面反馈、播放请求到位置回报分开，排除人手停顿。

交付一条可复跑的空输出命令和逐次 JSON 记录，带请求编号、版本、缓存命中、时间和异常。用伪终端覆盖真实事件循环，检查能否解释慢的一轮。分别报告冷启动和预热结果，性能数据不作为跨机器的通过门槛。

### 4.2 · 快速切换时只播最后一次选择

[播放代码](../../experiments/terminal/transport.py)使用单个后台线程。取消排队任务与中止已开始的合成是两件事。先用可控的慢任务重现 A → B → A、渲染中暂停、取消预览、重载和退出，检查旧任务是否占用等待时间、改变诊断或触发过期播放。

验收时最后一次有效请求决定播放版本和位置，取消后保持静音，失败能恢复。让测试通过控制任务完成顺序验证行为，不依赖机器恰好跑得够慢。根据 4.1 的结果决定是否要改唤醒方式、合并请求或减少重复复核。

### 4.3 · 从同一拍对听一处修改

[当前预览](../../experiments/terminal/panel.py)从最早变化前四分之一拍开始，仍准备整曲 WAV。先用完整混音截取同一帧区间作为参照，试一个包含前后文的短片段。普通逐音编辑和规则预览各走一遍。沿用显式播放、A/B 共用增益、冲突阻止试听和导出的约束。

覆盖移动、缩短、删除、跨窗口延音、静音和独听。起点要带上此前已经起音的声部，终点覆盖旧版和新版的相关尾音。检查实际文件回读与参照切片一致、区间外无误改、取消恢复位置、提交可撤销。短片段先验证听到的内容，整曲分轨是否需要按区间计算由测量决定。

### 4.4 · 按实测结果选择一项优化

- 若按键反馈主要耗在乐谱复核，先分解 Nix 求值、数据交换和 Python 检查。优化后与完整复核对照事件、冲突和力度来源。
- 若等待主要发生在后台完成到主循环发现结果之间，比较完成通知与现有轮询，记录空闲开销和快速取消的行为。
- 若主要耗在播放启动或定位，先区分状态回报延迟与实际播放延迟，再对照短片段播放和复用播放进程。mpv 继续作为临时测量工具。

用同一组输入复测，保留可读的前后对照和完整渲染参照。阶段结束时提供一组真人试听按键，分别判断等待是否打断编辑、两版是否容易比较、尾音是否自然。只有真人听测后再记录听感结论。

## 暂留讨论

优先试从同一起点重听，连续播放中原位切换和无缝循环需要另定听感目标。正式播放后端、会话格式、多规则叠加和跨音效果总线均不在本轮预先定案。若下一步更想推进 Nix 创作语义，最小的独立题目是让同一个 `soften` 函数接受不同倍率，验证旧会话重开和来源解释。

## 复跑空输出探针

在项目根目录用 Bash 执行，需要本地 mpv。预热一次后，力度从 0.46 递增至 0.55，两种间隔交替，各五轮。输出列顺序与上表相同，首列间隔以秒表示。这里只模拟检查节奏，4.1 还需补齐真实终端路径。

```bash
(
cd experiments/terminal || exit 1
python -B - <<'PY'
from time import perf_counter as now, sleep
from statistics import median
from studio import Study, address
from pathlib import Path

s = Study(project=Path("../nixscore/examples/estuary/song.nix"), silent=True)
p = s.player
try:
    s.index = next(i for i, e in enumerate(s.events)
                   if address(e["ref"]) == "lead/home/1/curve/land")
    s.param = 2
    def trial(v, interval):
        s.action("i")
        t = now()
        s.adjust(1, pick=v)
        s.action("\r")
        assert abs(s.note["velocity"] - v) < 1e-9
        edit = now() - t
        s.seek(49)
        start = now()
        s.action(" ")
        launched = None
        while p.at <= 49:
            s.tick()
            assert p.active and now()-start < 10, s.message
            if p.state == "PLAY" and launched is None:
                launched = now()
            if p.at <= 49:
                sleep(interval)
        end = now()
        s.action(" ")
        return (edit*1000, p.report["readyMs"], (launched-start)*1000, (end-start)*1000)
    trial(.45, .05)
    groups = {.05: [], .005: []}
    for i in range(46, 56):
        delay = .05 if i % 2 == 0 else .005
        groups[delay].append(trial(i/100, delay))
    for delay, rows in groups.items():
        print(delay, [round(median(c), 2) for c in zip(*rows)])
finally:
    p.close()
PY
)
```
