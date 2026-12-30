const beats = q(study.after.length);
const seconds = 60 / stats.bpm;
const duration = stats.A.frames / stats.rate;
const first = stats.firstChangedFrame / stats.rate;
const last = stats.lastChangedFrame / stats.rate;
const from = Math.max(0, first - seconds * .5);
const to = Math.min(duration, last + seconds);
const slider = document.querySelector("input");
slider.max = duration;
document.title = "NixSynth · " + study.title;
document.querySelector("h1").textContent = study.title;
document.querySelector("header span").textContent = "◆ NIXSYNTH / 02";
document.querySelector("main > p").textContent =
  "在同一份编排里比较局部修改。橙色标出编辑目标，浅色轮廓表示同源音符。";
$("mode0").textContent = "A　无编辑";
const gateOrder = data.action === "gate-order";
const swing = data.action === "swing";
const fraction = d => d.den === 1 ? String(d.num) : d.num + "/" + d.den;
if (swing) {
  document.querySelector("header span").textContent = "◆ NIXSYNTH / 08";
  document.querySelector("main > p").textContent =
    "橙色的四个弱拍都推迟了 " + fraction(data.paths[0][0].params.by) +
    " 拍。上条 A 保持按键时长，下条 B 在原拍位松键。按 1、2 对听，按 3 听差分与回声。";
  $("mode0").textContent = "A　保持时长";
  $("mode1").textContent = "B　保持松键";
  document.querySelector("h2").textContent = "同一小节的两种摇摆奏法";
} else if (gateOrder) {
  document.querySelector("header span").textContent = "◆ NIXSYNTH / 07";
  document.querySelector("main > p").textContent =
    "橙色音符同时起音。上条是 A，下条是 B。按 1、2 比较松键后的余音，按 3 单听差分。";
  $("mode0").textContent = "A　先减半";
  $("mode1").textContent = "B　先限长";
  document.querySelector("h2").textContent = "两种顺序下的时值（拍）";
  for (const [index, path] of data.paths.entries()) {
    const row = document.createElement("p");
    const steps = path.map(s => (s.name === "scaleGate" ? "减半" :
      "限长至 " + fraction(s.params.limit)) + " → " + fraction(s.output.duration));
    row.textContent = (index ? "B　" : "A　") + fraction(path[0].input.duration) + " → " + steps.join(" → ");
    document.querySelector(".trace").appendChild(row);
  }
} else if (data.action === "pitch-order") {
  document.querySelector("header span").textContent = "◆ NIXSYNTH / 06";
  const hint = document.querySelector("main > p");
  const threshold = data.paths[0][1].params.threshold;
  const amount = Math.round((1-data.paths[0][1].params.factor)*100);
  hint.textContent = "橙色音符升高八度。力度规则遇到 MIDI 音高达到 " + threshold +
    " 的音就把力度降低 " + amount + "%。按 1、2 对听，按 3 单听差分。";
  $("mode0").textContent = "A　先升八度";
  $("mode1").textContent = "B　先调力度";
  document.querySelector("h2").textContent = "同一个音的两条计算路径";
  const legend = document.createElement("small");
  legend.textContent = "每一步显示 MIDI 音高 / 力度";
  document.querySelector(".trace").appendChild(legend);
  const describe = note => note.pitch + " / " + Number(note.velocity.toPrecision(6));
  for (const [index, path] of data.paths.entries()) {
    const row = document.createElement("p");
    const steps = path.map(s => (s.name === "lift" ? "升八度" :
      s.writes.length ? "减轻" : "未达阈值") + " " + describe(s.output));
    row.textContent = (index ? "B　" : "A　") + describe(path[0].input) + " → " + steps.join(" → ");
    document.querySelector(".trace").appendChild(row);
  }
} else if (data.action === "batch") {
  $("mode0").textContent = "A　操作前";
  $("mode1").textContent = "B　操作后";
  document.querySelector("main > p").textContent =
    "橙色标出固定选区，包括转位时保持原音高的成员。卷帘显示 B 版，两版都保留原有手调。";
} else if (data.action === "refresh") {
  document.querySelector("header span").textContent = "◆ NIXSYNTH / 03";
  document.querySelector("main > p").textContent =
    "橙色标出准备加入规则的新成员。两版保留原选区和手工修改。";
  $("mode0").textContent = "A　原选区";
  $("mode1").textContent = "B　加入新成员";
} else if (data.action) {
  const labels = {
    "manual-first":["先规则，再手调","先手调，再规则"],
    "rule-first":["先手调，再规则","先规则，再手调"],
    bypass:["启用规则","旁通规则"],
    enable:["旁通规则","启用规则"]
  }[data.action];
  document.querySelector("header span").textContent = "◆ NIXSYNTH / 03";
  document.querySelector("main > p").textContent =
    "两版使用相同的手调值与公共增益。橙色标出最终力度改变的音，按 3 单听差分。";
  $("mode0").textContent = "A　" + labels[0];
  $("mode1").textContent = "B　" + labels[1];
  const steps = {inherited:"继承",manual:"手调",rule:"规则",bypass:"旁通"};
  const route = path => path.map(s =>
    steps[s.step] + " " + Number(s.value.toPrecision(5))).join(" → ");
  const hint = document.querySelector("main > p");
  hint.style.whiteSpace = "pre-line";
  hint.textContent += (data.targets.length > 1 ? "\n以首个变化的音为例" : "") +
    "\nA　" + route(data.paths[0]) + "\nB　" + route(data.paths[1]);
}
$("tempo").textContent = (data.clock ? data.clock.map(r=>+(60/r[2]).toFixed(3)).join(" → ") : stats.bpm)
  + " BPM · " + beats + " BEATS";
if (data.fields.includes("timeline"))
  document.querySelector("main > p").textContent =
    "卷帘按 B 版显示。A、B 和差分按秒对齐，变速后同一时刻可能对应不同拍位。";
$("format").textContent = (stats.rate/1000) + " kHz · 24 bit · " + stats.A.frames + " frames";
$("reuse").textContent = "复用 " + stats.reusedVoices + " / " + events.length + " 个音";
$("address").textContent = data.targets.join(" · ") || "时间轴";
document.querySelector(".metrics small").textContent = "编辑涉及的字段";
$("picks").textContent = data.fields.join(" · ");
if (gateOrder || swing) {
  document.querySelector(".metrics small").textContent = "时值 A → B（拍）";
  $("picks").textContent = data.paths.map(p => fraction(p.at(-1).output.duration)).join(" → ");
} else if (data.action === "pitch-order") {
  document.querySelector(".metrics small").textContent = "力度 A → B";
  $("picks").textContent = data.paths.map(p => Number(p.at(-1).output.velocity.toPrecision(6))).join(" → ");
  document.querySelector(".metrics div:nth-child(2) small").textContent = "最终音高 · 拍位";
}
$("picks").style.fontSize = "16px";
if (data.targets.length > 1) {
  $("address").textContent = data.targets.length + " 个音";
  $("address").title = data.targets.join(" · ") || "时间轴";
  document.querySelector(".metrics div:nth-child(2) small").textContent = "首个编辑目标 · 音高与拍位";
}
if (stats.rmsGainB) {
  document.querySelector("main > p").textContent =
    "两版已按整曲均方根电平对齐。B 的增益调整为 " + (20*Math.log10(stats.rmsGainB)).toFixed(2) + " dB。";
}
$("note").textContent = edit ? "MIDI " + edit.effective.pitch + " · " + q(edit.effective.at) : "全曲";
$("window").textContent = first.toFixed(2) + " – " + last.toFixed(2);
const labels = document.querySelector(".labels");
labels.textContent = "";
for(let i=0;i<4;i++){
  const label=document.createElement("span");
  label.textContent=String(i*beats/4)+" 拍";
  labels.appendChild(label);
}
const svg = document.querySelector("svg");
function rect(x,y,width,height,fill,stroke="none",r=0) {
  const node = document.createElementNS("http://www.w3.org/2000/svg","rect");
  for (const [k,v] of Object.entries({x,y,width,height,fill,stroke,rx:r})) node.setAttribute(k,v);
  svg.appendChild(node);
  return node;
}
const scale = 960/beats;
const region = rect(scoreAt(from)*scale,0,(scoreAt(to)-scoreAt(from))*scale,228,"#28312f");
if (data.signatures) {
  data.signatures.forEach((row, i, rows) => {
    const end = rows[i+1] ? q(rows[i+1].at) : beats;
    const bar = row.numerator * 4 / row.denominator;
    const step = bar * Math.max(1, Math.ceil(beats / (100*bar)));
    let start = q(row.at);
    const partial = row.pickup ?? row.short;
    if (partial != null) {
      rect(start*scale,0,1,228,"#4d5f5c");
      start += typeof partial === "number" ? partial : q(partial);
    }
    for (let at=start; at<end; at+=step) rect(at*scale,0,1,228,"#4d5f5c");
  });
} else {
  for(let i=0;i<beats;i+=Math.max(1,Math.ceil(beats/100))) rect(i*scale,0,1,228,i%4?"#243331":"#4d5f5c");
}
const high = events.reduce((v,e)=>Math.max(v,e.effective.pitch),0);
const low = events.reduce((v,e)=>Math.min(v,e.effective.pitch),127);
const colors = ["#83bbdb","#9a89cf","#577686","#679597","#78d8c0","#cad58f","#c2879b","#8894bc"];
for(const event of [...events].sort((a,b)=>Number(!!a.edit)-Number(!!b.edit))){
  const v=event.effective;
  const same=edit && event.ref.pattern===edit.ref.pattern && event.ref.event===edit.ref.event;
  const color=event.edit?"#ffba76":colors[study.tracks.indexOf(v.track)%colors.length];
  const x=q(v.at)*scale, y=12+(high-v.pitch)*196/Math.max(1,high-low);
  const width=Math.max(1,q(v.duration)*scale);
  if ((gateOrder || swing) && event.edit) {
    for (const [i, path] of data.paths.entries())
      rect(x,y-4+i*8,q(path.at(-1).output.duration)*scale,5,color,"none",1);
    continue;
  }
  if(same||event.edit)rect(x-2,y-3,width+4,11,"none",event.edit?"#ffba76":"#e3eee8",2);
  rect(x,y,width,5,event.muted?"#344343":color,"none",1);
}
