// Smoke test for the offline page without a browser or audio device.
// Use real embedded WAV bytes and a simulated Web Audio clock.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const directory = process.argv[2];
const target = process.argv[3];
const html = fs.readFileSync(path.join(directory, "listen.html"), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const elements = new Map();
const element = () => ({
  style:{}, children:[], setAttribute(k,v){this[k]=String(v)},
  appendChild(child){this.children.push(child)}
});
function get(k){
  if (!elements.has(k)) elements.set(k,element());
  return elements.get(k);
}
const document = {getElementById:get,querySelector:get,createElementNS:element,createElement:element};
const gains=[],sources=[];
let ctx, animation;
class AudioContext {
  constructor(){ctx=this;this.currentTime=0;}
  async resume(){}
  async decodeAudioData(data){return Buffer.from(data);}
  createGain(){
    const g = {connect(){}, gain:{setTargetAtTime(value){this.value=value}}};
    gains.push(g);
    return g;
  }
  createBufferSource(){
    const src={start(when,offset){this.startAt=[when,offset]},stop(){this.stopped=true},connect(){},disconnect(){}};
    sources.push(src);
    return src;
  }
}
vm.runInNewContext(script, {
  document, AudioContext, atob,
  requestAnimationFrame(f){animation=f;},cancelAnimationFrame(){animation=null;}
});
(async()=>{
  assert.equal(get("mode1")["aria-pressed"], "true");
  assert.equal(get("address").textContent, target || "c/high/lights/hit");
  if(target){
    assert.ok(get("picks").textContent.includes(process.argv[4] || "velocity"));
    if(get("mode0").textContent === "A　保持时长"){
      assert.equal(get("mode1").textContent, "B　保持松键");
      assert.match(get("main > p").textContent, /1\/6/);
      const bars = get("svg").children.filter(r=>r.fill==="#ffba76");
      assert.equal(bars.length, 8);
      for(let i=0;i<8;i+=2){
        assert.equal(bars[i].x, bars[i+1].x);
        assert.ok(Number(bars[i].width)>Number(bars[i+1].width));
      }
    }
    if(get("mode0").textContent === "A　先减半"){
      assert.equal(get("mode1").textContent, "B　先限长");
      const [a,b] = get(".trace").children.slice(-2);
      assert.match(a.textContent, /^A　.*减半.*限长/);
      assert.match(b.textContent, /^B　.*限长.*减半/);
      const [top, bottom] = get("svg").children.filter(r=>r.fill==="#ffba76");
      assert.equal(top.x, bottom.x);
      assert.equal(Number(top.width), 2*Number(bottom.width));
    }
    if(get("mode0").textContent === "A　先升八度"){
      assert.equal(get("mode1").textContent, "B　先调力度");
      const [a,b] = get(".trace").children.slice(-2);
      assert.match(a.textContent, /^A　.*升八度.*减轻/);
      assert.match(b.textContent, /^B　.*未达阈值.*升八度/);
    }
    assert.ok(get("svg").children.length>2);
    assert.ok(get("svg").children.every(node=>Number(node.y)>=0 && Number(node.y)<228));
  }else{
    assert.equal(get("svg").children.length, 58);
  }
  await get("play").onclick();
  const names=["A", "B", "B-minus-A"];
  for(const [i,src] of sources.entries()){
    assert.deepEqual(src.buffer,fs.readFileSync(path.join(directory,names[i]+".wav")));
    assert.equal(src.loop,true);
    assert.deepEqual(src.startAt,[0,src.loopStart]);
  }
  assert.equal(sources.length,3);
  get("mode2").onclick();
  assert.deepEqual(gains.map(g=>g.gain.value), [0,0,1]);
  ctx.currentTime=4;
  animation();
  assert.ok(get("input").value>=sources[0].loopStart && get("input").value<sources[0].loopEnd);
  get("loop").onclick();
  assert.ok(sources.slice(0,3).every(s=>s.stopped));
  assert.ok(sources.slice(3).every(s=>!s.loop&&s.startAt[1]===0));
  get("input").value=2;
  get("input").oninput();
  assert.deepEqual(sources.at(-1).startAt,[4,2]);
  await get("play").onclick();
  assert.ok(sources.every(s=>s.stopped));
  assert.equal(animation,null);
  await get("play").onclick();
  ctx.currentTime=Number(get("input").max)+10;
  animation();
  assert.equal(get("input").value,0);
  assert.equal(animation,null);
  console.log("Embedded audio, transport, loop, seek and switching passed using a simulated clock.");
})().catch(e=>{console.error(e);process.exitCode=1;});
