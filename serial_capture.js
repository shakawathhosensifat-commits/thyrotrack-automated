
class ByteReader {
  constructor(reader){this.reader=reader;this.chunk=new Uint8Array(0);this.pos=0}
  async fill(deadline){while(this.pos>=this.chunk.length){const left=deadline-Date.now();if(left<=0)throw Error("Serial response timed out");let timer;try{const r=await Promise.race([this.reader.read(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("Serial response timed out")),left)})]);if(r.done)throw Error("ESP32 disconnected");this.chunk=r.value;this.pos=0}finally{clearTimeout(timer)}}}
  async line(deadline){const bytes=[];while(true){await this.fill(deadline);const b=this.chunk[this.pos++];if(b===10){const s=String.fromCharCode(...bytes).trim();if(s)return s;bytes.length=0;continue}bytes.push(b);if(bytes.length>4096)throw Error("Invalid serial line")}}
  async exact(n,deadline){const out=new Uint8Array(n);let off=0;while(off<n){await this.fill(deadline);const count=Math.min(n-off,this.chunk.length-this.pos);out.set(this.chunk.subarray(this.pos,this.pos+count),off);this.pos+=count;off+=count}return out}
  async expect(prefix,deadline){while(true){let s=await this.line(deadline);if(s.startsWith("ERROR,"))throw Error(s);if(s.startsWith(prefix))return s}}
}


async function readNeck(wire,show,deadline){
  const rows=[],issues=[];let lines=0;
  while(true){
    const l=await wire.line(deadline);
    if(l==="NECK_END")break;
    if(++lines>32)throw Error("Neck response exceeded expected length; reconnect required");
    if(l.startsWith("ERROR,"))throw Error(l);
    const p=l.split(","),idx=Number(p[1]),v=Number(p[2]);
    if(p.length!==4||p[0]!=="N"||p[1].trim()===""||!Number.isInteger(idx)||idx<0||idx>=10||idx!==rows.length){
      issues.push("Unexpected or out-of-sequence row "+(rows.length+1));continue;
    }
    const ok=p[3]==="OK"&&p[2].trim()!==""&&Number.isInteger(v)&&v>=20&&v<=1200;
    rows.push({index:idx,value:ok?v:null,status:ok?"OK":"INVALID"});
    if(!ok)issues.push("Reading "+(idx+1)+": "+(p[3]==="INVALID"?"sensor INVALID (out of range or timeout)":"invalid status or distance"));
    const valid=rows.filter(r=>r.status==="OK").length;
    show("Neck: "+rows.length+"/10 received · "+valid+" valid"+(ok?"":" · reading "+(idx+1)+" invalid"),70+20*rows.length/10);
  }
  const valid=rows.filter(r=>r.status==="OK").length;
  return {rows,valid,issues,ok:rows.length===10&&valid>=8&&!issues.some(x=>x.startsWith("Unexpected"))};
}

export default function({parentElement,setTriggerValue}){
  const root=parentElement.querySelector(".serial-panel");
  const start=root.querySelector(".start"),cancel=root.querySelector(".cancel"),status=root.querySelector(".status"),progress=root.querySelector("progress"),consent=root.querySelector(".consent"),surface=root.querySelector(".surface");
  let port=null,reader=null,writer=null,active=false,aborted=false,readyResolve=null;
  const neckButton=document.createElement("button");
  neckButton.type="button";neckButton.className="start";neckButton.textContent="Start neck measurement";neckButton.hidden=true;neckButton.disabled=true;
  root.querySelector(".controls").appendChild(neckButton);
  neckButton.onclick=()=>{if(readyResolve){const done=readyResolve;readyResolve=null;neckButton.disabled=true;neckButton.hidden=true;done(true)}};
  function waitNeck(message){
    if(aborted)throw Error("Cancelled");
    show(message,70);neckButton.hidden=false;neckButton.disabled=false;
    return new Promise((resolve,reject)=>{readyResolve=ok=>{if(ok)resolve();else reject(Error("Cancelled"))}});
  }
  function cancelNeck(){if(readyResolve){const done=readyResolve;readyResolve=null;done(false)}neckButton.hidden=true;neckButton.disabled=true;}
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  const show=(s,n)=>{status.textContent=s;progress.value=n};
  const send=async s=>{if(aborted)throw Error("Cancelled");await writer.write(new TextEncoder().encode(s+"\n"))};
  async function close(){if(reader){try{await reader.cancel()}catch{}try{reader.releaseLock()}catch{}reader=null}if(writer){try{writer.releaseLock()}catch{}writer=null}if(port){try{await port.close()}catch{}port=null}}
  async function prep(text,n){for(let s=8;s>0;s--){if(aborted)throw Error("Cancelled");show(text+" · starting in "+s+" s",n);await sleep(1000)}}
  consent.onchange=()=>start.disabled=!consent.checked||active||!surface.checked;
  surface.onchange=()=>start.disabled=!consent.checked||active||!surface.checked;
  cancel.onclick=()=>{aborted=true;cancelNeck();cancel.disabled=true;show("Cancelling. Reset ESP32 if capture was interrupted.",0);reader?.cancel().catch(()=>{})};
  start.onclick=async()=>{
    if(active||!consent.checked||!surface.checked)return;
    if(!navigator.serial){show("Web Serial unavailable. Use desktop Edge or Chrome over HTTPS.",0);return}
    active=true;aborted=false;start.disabled=true;cancel.disabled=false;consent.disabled=true;surface.disabled=true;
    let output=null;
    try{
      port=await navigator.serial.requestPort();if(aborted)throw Error("Cancelled");
      await port.open({baudRate:115200,bufferSize:65536});reader=port.readable.getReader();writer=port.writable.getWriter();let wire=new ByteReader(reader);
      show("USB opened. Checking firmware and sensors…",5);await sleep(2500);
      await send("PING");await wire.expect("PONG",Date.now()+6000);
      await send("STATUS");const statusLine=await wire.expect("STATUS,",Date.now()+6000);
      if(!statusLine.includes("MPU6050,OK")||!statusLine.includes("VL53L0X,OK")||!statusLine.includes("INMP441_I2S,INIT_OK"))throw Error("Sensor initialization failed: "+statusLine);
      let samples=null;
      for(let attempt=0;attempt<2;attempt++){
        await prep((attempt?"Retry voice: ":"Voice: ")+"hold microphone 10–15 cm away; use study Hello task",12);
        await send("V");
        if(await wire.expect("VOICE_BEGIN,",Date.now()+12000)!=="VOICE_BEGIN,16000,64000")throw Error("Unexpected voice header");
        show("Voice recording/transfer · follow OLED",24);
        const raw=await wire.exact(128000,Date.now()+55000),dv=new DataView(raw.buffer);let peak=0,sum=0,clip=0;
        const x=Array.from({length:64000},(_,i)=>{let n=dv.getInt16(i*2,true);peak=Math.max(peak,Math.abs(n));sum+=n*n;if(Math.abs(n)>=32760)clip++;return n});
        await wire.expect("VOICE_END",Date.now()+10000);await wire.expect("VOICE_STATS,",Date.now()+6000);await wire.expect("VOICE_STOPPED",Date.now()+6000);
        await sleep(1800);
        if(peak>=500&&Math.sqrt(sum/64000)>=100&&clip<=64){samples=x;break}
        show("Weak or clipped voice. "+(attempt?"Capture rejected.":"Preparing one repeat."),24);
      }
      if(!samples)throw Error("Voice quality failed twice. Check microphone before retrying.");
      await prep("Tremor: secure sensor, maintain study posture",38);await send("T");
      if(await wire.expect("TREMOR_BEGIN,",Date.now()+12000)!=="TREMOR_BEGIN,1000,100")throw Error("Unexpected tremor header");
      const a=[],times=[],td=Date.now()+55000;
      while(true){const l=await wire.line(td);if(l==="TREMOR_END")break;const p=l.split(",");if(p.length!==10||p[0]!=="T"||p[9]!=="OK"||p[1]===""||Number(p[1])!==a.length||a.length>=1000||p.slice(2,9).some(v=>v.trim()===""||!Number.isFinite(Number(v))))throw Error("Invalid or missing tremor row");times.push(Number(p[2]));a.push(p.slice(3,9).map(Number));if(a.length%100===0)show("Tremor "+a.length+"/1000",38+25*a.length/1000)}
      if(a.length!==1000||times.some((t,i)=>t<0||(i&&t<=times[i-1]))||times.at(-1)-times[0]<8000||times.at(-1)-times[0]>12000)throw Error("Tremor count or timing outside protocol");
      await sleep(1800);
      let neck=null,attempt=0;
      let prompt="Voice and tremor saved in this session. Position the neck sensor securely, then click Start neck measurement. No countdown.";
      while(!neck){
        await waitNeck(prompt);
        attempt++;
        await send("N");
        if(await wire.expect("NECK_BEGIN,",Date.now()+15000)!=="NECK_BEGIN,10,300")throw Error("Unexpected neck header");
        show("Collecting ten neck readings; keep sensor fixed.",70);
        const result=await readNeck(wire,show,Date.now()+30000);
        await sleep(1800);
        if(result.ok){neck=result;break}
        prompt="Neck attempt "+attempt+": "+result.valid+"/10 valid, "+result.rows.length+"/10 received. "+result.issues.slice(0,4).join("; ")+". Adjust sensor and click to retry ONLY neck. Voice and tremor retained.";
      }
      if(aborted)throw Error("Cancelled");
      output={voice:samples,tremor:a,elapsed_ms:times,neck:neck.rows.map(r=>r.value),neck_status:neck.rows.map(r=>r.status),neck_attempts:attempt,consented:true,uncovered:true};show("All captures complete. Sending to cloud for research inference…",100);
    }catch(e){show("Capture stopped: "+e.message,0)}
    finally{cancelNeck();await close();active=false;cancel.disabled=true;consent.disabled=false;surface.disabled=false;start.disabled=!consent.checked||!surface.checked;}
    if(output&&!aborted)setTriggerValue("capture",output)
  };
  return ()=>{aborted=true;cancelNeck();close().catch(()=>{})};
}
