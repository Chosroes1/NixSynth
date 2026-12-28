const focus = q(edit.effective.at);
const beats = q(study.after.length);
const seconds = 60 / stats.bpm;
const duration = stats.A.frames / stats.rate;
const from = (focus - 0.25) * seconds, to = (focus + 1.75) * seconds;
const slider = document.querySelector("input");
slider.max = duration;
$("tempo").textContent = stats.bpm + " BPM · " + beats + " BEATS";
$("format").textContent = (stats.rate/1000) + " kHz · 24 bit · " + stats.A.frames + " frames";
$("reuse").textContent = "复用 " + stats.reusedVoices + " / " + events.length + " 个音";
$("address").textContent = [...edit.ref.path,edit.ref.pattern,edit.ref.event].join("/");
$("picks").textContent = edit.inherited.params.pick + " → " + edit.effective.params.pick;
$("note").textContent = "MIDI " + edit.effective.pitch + " · " + focus;
$("window").textContent = (stats.firstChangedFrame/stats.rate).toFixed(2) + " – " +
  (stats.lastChangedFrame/stats.rate).toFixed(2);
const svg = document.querySelector("svg");
function rect(x,y,width,height,fill,stroke="none",r=0) {
  const node = document.createElementNS("http://www.w3.org/2000/svg","rect");
  for (const [k,v] of Object.entries({x,y,width,height,fill,stroke,rx:r})) node.setAttribute(k,v);
  svg.appendChild(node);
  return node;
}
const scale = 960/beats;
const region = rect(from/seconds*scale,0,(to-from)/seconds*scale,228,"#28312f");
for(let i=0;i<beats;i++) rect(i*scale,0,1,228,i%4?"#243331":"#4d5f5c");
for (const event of events) {
  const v=event.effective, same=event.ref.pattern===edit.ref.pattern && event.ref.event===edit.ref.event;
  const color=event.edit?"#ffba76":event.ref.pattern==="lights"?"#78d8c0":"#7d9fc8";
  const x=q(v.at)*scale, y=18+(76-v.pitch)*7;
  if (same) rect(x-2,y-4,q(v.duration)*scale+6,16,"none",event.edit?"#ffba76":"#e3eee8",3);
  rect(x+1,y,q(v.duration)*scale,8,color,"none",2);
}
