// Exercise the generated, standalone gain study with a simulated Web Audio clock.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const dir = process.argv[2];
const html=fs.readFileSync(path.join(dir, "listen.html"), "utf8");
const report=JSON.parse(fs.readFileSync(path.join(dir, "report.json")));
const controls={};
function get(id){
  return controls[id] ||= {setAttribute(k,v){this[k]=v;}};
}
get("scenario").value="release";
get("prefix").checked=true;
const sources=[];
class AudioContext {
  currentTime=0;
  async resume(){}
  async decodeAudioData(buffer){
    const bytes=Buffer.from(buffer);
    assert.equal(bytes.toString("ascii",0,4),"RIFF");
    return {bytes,duration:bytes.readUInt32LE(40)/6/report.rate};
  }
  createBufferSource(){
    const src={connect(){},start(...args){this.args=args;},stop(){this.stopped=true;}};
    sources.push(src);
    return src;
  }
  createGain(){
    return {connect(){},gain:{setValueAtTime(){},linearRampToValueAtTime(){}}};
  }
}
vm.runInNewContext(html.split("<script>")[1].split("</script>")[0],{
  document:{getElementById:get}, AudioContext, atob
});
(async()=>{
  for(const [scenario,methods] of Object.entries(report.cases)){
    get("scenario").value=scenario;
    get("scenario").onchange();
    for(const [method,row] of Object.entries(methods)){
      get(method).onclick();
      assert.equal(get(method)["aria-pressed"],"true");
      assert.equal(parseFloat(get("delta").textContent), Number(row.prefixDb.toFixed(2)));
      assert.ok(get("plotB").innerHTML.includes("<path"));
      await get("both").onclick();
      const [a,b]=sources.slice(-2);
      assert.deepEqual(a.buffer.bytes,fs.readFileSync(path.join(dir,row.A.file)));
      assert.deepEqual(b.buffer.bytes,fs.readFileSync(path.join(dir,row.B.file)));
      assert.equal(a.args[2],.4);
      assert.equal(b.args[2],.4);
      assert.ok(Math.abs(b.args[0]-a.args[0]-.7)<1e-9);
      get("stop").onclick();
      assert.ok(a.stopped && b.stopped);
    }
  }
  get("prefix").checked=false;
  get("scenario").value="gate";
  get("scenario").onchange();
  await get("b").onclick();
  assert.equal(sources.at(-1).args[2],2.3);
  sources.at(-1).onended();
  assert.equal(get("status").textContent,"播放完毕");
})().catch(e=>{console.error(e); process.exitCode=1;});
