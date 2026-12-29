# 第八阶段 · 把弱拍弹晚一点，松键要跟着走吗？

2026-12-29。接续[第七阶段的时值实验](007-articulation.md)。8.1 至 8.4 已实现。下文保留原计划与独立对照。见[起音规则、会话和试听结果](008-onset.md)。长期接口和会话格式仍待讨论。

## 先听一小节的摇摆节奏

在[《Estuary》](../../experiments/nixscore/examples/estuary/song.nix)的 `glass/home/1` 中，每拍有两个等距的八分音符。把每拍的第二个音从半拍处推迟到 2/3 拍处，起音间隔就从 1∶1 变为 2∶1。只改这一小节，下一小节恢复均分。听两处差异，先听节奏怎么摇摆，再听每个弱拍和下一拍之间是叠在一起还是留有空隙。

下表以每拍开头为零点。最后一个弱拍对应 `glass/home/1/glass-dm-full/step-7`，这一拍从全曲第 51 拍开始。表中只比较按键，乐器释放和效果尾音另算。

| 版本 | 起音 | 按键时长 | 松键 | 与下一拍的关系 |
| --- | ---: | ---: | ---: | --- |
| 原谱 | 1/2 | 3/8 | 7/8 | 留出 1/8 拍 |
| A 保持时长 | 2/3 | 3/8 | 25/24 | 重叠 1/24 拍 |
| B 保持松键 | 2/3 | 5/24 | 7/8 | 留出 1/8 拍 |

两版各改了 455 个音中的 4 个，乐谱仍为 64 拍。回读 480 PPQ 的 MIDI，A 的 4 次起音和 4 次松键各推迟 80 tick，B 只有 4 次起音推迟。用相同增益渲染了第 48 至 56 拍的 `glass` 干声并回读 WAV。拨弦乐器按整音 RMS 归一化，B 的起音电平也可能变化，听感待判断。

## 用现有编辑层复核

从项目根目录运行。这里把 B 的时长算好后写成固定值，供后续规则实验独立对照。

```sh
nix eval --json --file - <<'NIX'
let
  p = ./experiments/nixscore;
  lib = import (p + "/compose.nix");
  inherit (lib.time) fraction add subtract;
  inherit (import (p + "/examples/estuary/song.nix") { inherit lib; }) score;
  inherit (import (p + "/edits.nix")) resolve;
  selected = builtins.filter (e: e.ref.path == [ "glass" "home" "1" ]
    && builtins.elem e.ref.event [ "step-1" "step-3" "step-5" "step-7" ]) score.events;
  shift = fraction 1 6;
  move = keepOff: e: { inherit (e) ref; inherit shift; }
    // (if keepOff then { set.duration = subtract e.value.duration shift; } else {});
  show = edits:
    let
      result = resolve score edits;
      last = builtins.head (builtins.filter (e: e.ref == (builtins.elemAt selected 3).ref) result.events);
      n = last.effective;
    in assert result.issues == []; {
      changed = builtins.length (builtins.filter (e: e.inherited != e.effective) result.events);
      inherit (n) at duration;
      off = add n.at n.duration;
    };
in assert builtins.length selected == 4; {
  original = show [];
  A = show (map (move false) selected);
  B = show (map (move true) selected);
}
NIX
```

## 为什么要保存操作意图

[终端](../../experiments/terminal/model.py)和命令行的 `--shift` 已经能做 A。[第七阶段的规则](../../experiments/nixscore/articulation.nix)能组合音高、力度和时长，仍禁止写入起音。B 暴露了两者之间的缺口。

假设原型把时长从 3/8 改为 1/2 拍，起音仍在半拍处。重开固定时长的 B 会继续按住 5/24 拍，在 7/8 拍松键。若保存的是“保留这一步输入音符的松键”，新时长应为 1/3 拍，正好在下一拍松键。**同一份旧谱上听起来相同的两次编辑，换一份原谱就能检验是否保留了作者意图。**

## 建议的实验顺序

| 步骤 | 通过条件 |
| --- | --- |
| 8.1 单音与顺序 | 用两个 Nix 函数分别实现 A、B。松键从当前起音和时长推导。把 B 和时长减半交换顺序，原时长 3/8 拍时，先 B 后减半得到 5/48 拍，先减半后 B 得到 1/48 拍。逐步拒绝负起音和非正时长。 |
| 8.2 选区与边界 | 只对选中小节应用摇摆。把“原谱落在半拍处”和“当前音仍在半拍处”写成两种判断，验证同轮选区读输入谱、步骤读上一步结果。跨小节、改变先后顺序或同刻同音时仍能按引用追踪。 |
| 8.3 会话重开 | 用原型改为半拍的反例，比较固定手调与跟随规则。重复重开不能累计偏移。再把弱拍从原位置移走，区分跟随原成员和重新按拍位选区。地址复用或组内越界时能解释暂停原因，有冲突时禁止试听与导出。 |
| 8.4 工程验证 | 复核上表的 MIDI 绝对时刻，验证同音重触发与重叠拒绝。比较旧位置、新位置及尾音的缓存重建与全量渲染，加入带反馈的多轨对照。区分整音增益、按键重叠和实际尾音。 |

建议第一轮只在编排完成的整谱上移动起音。沿用终端的范围 `0 ≤ at < score.length`，允许跨内部小节线，保持总长度和后续音的位置。专门试第 0 拍提前、恰好移到全曲末拍、松键越过末拍三种情况。当前[局部编辑层](../../experiments/nixscore/edits.nix)只检查起音下界，这项上界建议仅用于新实验。

第一轮沿用固定 BPM 和现有播放后端。变速、变拍号、导入 MIDI 的任意消息重排及旧会话迁移另议。完成 8.1 至 8.3 后，再判断哪些操作适合进入终端。
