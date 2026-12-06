/* SomniLoop Originals: all compositions and procedural sound generated locally.
 * No external audio, playback service, network request, or clinical claim. */
(function(root){
'use strict';
const RATE=22050, LOOP=24, MAX_GAIN=.06;
const TRACKS={
  stillness:{name:'Stillness',description:'Soft piano-like arpeggios'},
  rain:{name:'Midnight Rain',description:'Filtered rain ambience'},
  weightless:{name:'Weightless',description:'Slow harmonic pads'},
  horizons:{name:'Quiet Horizons',description:'Warm bell-like melody'}
};
const hz=n=>440*Math.pow(2,(n-69)/12);
function renderTrack(id,rate=RATE){
  if(!Object.hasOwn(TRACKS,id))throw Error('Unknown soundtrack');
  const n=rate*LOOP,a=new Float32Array(n),tau=2*Math.PI;
  const chords=[[48,55,59,64],[45,52,55,60],[41,48,52,57],[43,50,55,62]];
  // Wrap notes around the loop boundary, including their decay tails.
  function note(midi,start,duration,level,kind){
    const f=hz(midi),length=Math.floor(duration*rate),begin=Math.floor(start*rate);
    for(let k=0;k<length;k++){
      const t=k/rate,p=tau*f*t,remaining=duration-t;
      const envelope=Math.min(1,t/(kind==='pad'?.9:.045))*Math.min(1,remaining/(kind==='pad'?1.3:.3));
      const decay=kind==='pad'?1:Math.exp(-t/(kind==='bell'?1.4:.85));
      const tone=kind==='pad'?.83*Math.sin(p)+.12*Math.sin(p*2)+.05*Math.sin(p*3):
        kind==='bell'?.78*Math.sin(p)+.15*Math.sin(p*2.01)+.07*Math.sin(p*3.02):
        .8*Math.sin(p)+.15*Math.sin(2*p)+.05*Math.sin(3*p);
      a[(begin+k)%n]+=level*envelope*decay*tone;
    }
  }
  if(id==='rain'){
    let seed=91723,slow=0,mid=0;
    for(let i=0;i<n;i++){
      seed=(Math.imul(1664525,seed)+1013904223)>>>0;
      const white=seed/2147483648-1;
      slow+=.025*(white-slow);mid+=.18*(white-mid);
      a[i]=.72*slow+.24*(mid-slow)+.04*white;
    }
    // Smooth loop boundary without importing recorded rain.
    const fade=Math.floor(rate*.25);
    for(let i=0;i<fade;i++){a[i]*=i/fade;a[n-1-i]*=i/fade;}
  }else{
    chords.forEach((c,j)=>{
      const start=j*6;
      if(id==='weightless'){
        c.forEach(m=>note(m,start,7.4,.18,'pad'));
      }else if(id==='stillness'){
        [0,2,1,3,2,1].forEach((k,i)=>note(c[k]+(k===0?0:12),start+i,3.2,.17,'piano'));
        note(c[0],start,4.5,.14,'piano');
      }else{
        c.forEach(m=>note(m,start,6.5,.10,'pad'));
        [2,3,1].forEach((k,i)=>note(c[k]+12,start+.4+i*1.75,4,.17,'bell'));
      }
    });
  }
  let peak=0;
  for(const v of a)peak=Math.max(peak,Math.abs(v));
  if(peak>0)for(let i=0;i<n;i++)a[i]*=.85/peak;
  return a;
}
class Studio{
  constructor(notify=()=>{}){this.notify=notify;this.ctx=null;this.cache=new Map();this.local=null;this.loadToken=0;this.token=0;this.active=null;}
  async unlock(){
    const C=root.AudioContext||root.webkitAudioContext;
    if(!C)throw Error('Web Audio is unavailable');
    this.ctx??=new C();await this.ctx.resume();
  }
  async load(file){
    const token=++this.loadToken;this.local=null;
    if(!file)throw Error('Choose a local audio file');
    if(file.size>20*1024*1024)throw Error('Choose a file under 20 MB');
    await this.unlock();
    const buffer=await this.ctx.decodeAudioData(await file.arrayBuffer());
    if(token!==this.loadToken)throw Error('Audio selection changed');
    if(!Number.isFinite(buffer.duration)||buffer.duration<=0||buffer.duration>600)
      throw Error('Choose audio shorter than 10 minutes');
    // Normalize imported audio peak, with a shared bounded digital output gain.
    let peak=0;
    for(let c=0;c<buffer.numberOfChannels;c++)for(const v of buffer.getChannelData(c))peak=Math.max(peak,Math.abs(v));
    if(!Number.isFinite(peak)||peak===0)throw Error('Audio is empty or invalid');
    if(peak>1)for(let c=0;c<buffer.numberOfChannels;c++){const a=buffer.getChannelData(c);for(let i=0;i<a.length;i++)a[i]/=peak;}
    this.local={buffer,name:file.name};return this.local.name;
  }
  stop(){
    this.token++;
    const current=this.active;this.active=null;
    if(current){
      const t=this.ctx.currentTime;
      try{const p=current.gain.gain;if(p.cancelAndHoldAtTime)p.cancelAndHoldAtTime(t);else{p.cancelScheduledValues(t);p.setValueAtTime(Math.min(MAX_GAIN,p.value),t);}p.linearRampToValueAtTime(0,t+.12);current.source.stop(t+.13);}catch{try{current.source.disconnect()}catch{}}
    }
    this.notify('Audio off');
  }
  async play(id,seconds,volume=.4,kind='preview'){
    if(!Number.isFinite(seconds)||seconds<=0||seconds>300||(kind==='synthetic'&&seconds>10))throw Error('Invalid audio duration');
    if(!Number.isFinite(volume))throw Error('Invalid volume');
    this.stop();const token=this.token;
    await this.unlock();if(token!==this.token)return null;
    let buffer,name;
    if(id==='local'){
      if(!this.local)throw Error('Load a local audio file first');
      ({buffer,name}=this.local);
    }else{
      if(!Object.hasOwn(TRACKS,id))throw Error('Unknown track');
      name=TRACKS[id].name;
      if(!this.cache.has(id)){const pcm=renderTrack(id);const b=this.ctx.createBuffer(1,pcm.length,RATE);b.copyToChannel(pcm,0);this.cache.set(id,b);}
      buffer=this.cache.get(id);
    }
    if(token!==this.token)return null;
    const source=this.ctx.createBufferSource(),gain=this.ctx.createGain(),t=this.ctx.currentTime;
    source.buffer=buffer;source.loop=id!=='local';const duration=source.loop?seconds:Math.min(seconds,buffer.duration);
    const level=MAX_GAIN*Math.min(1,Math.max(0,volume)),fade=Math.min(1.2,duration/3);
    gain.gain.setValueAtTime(0,t);gain.gain.linearRampToValueAtTime(level,t+fade);gain.gain.setValueAtTime(level,t+duration-fade);gain.gain.linearRampToValueAtTime(0,t+duration);
    source.connect(gain).connect(this.ctx.destination);
    this.active={source,gain};
    source.onended=()=>{source.disconnect();gain.disconnect();if(token===this.token){this.active=null;this.notify('Audio finished');}};
    try{source.start(t);source.stop(t+duration);}catch(e){this.stop();throw e;}
    this.notify(name+' · '+duration.toFixed(1)+' s · '+(kind==='synthetic'?'synthetic trigger':'manual preview'));
    return {track:id,name,duration,kind,digital_gain:level};
  }
}
const api={Studio,TRACKS,renderTrack,RATE,LOOP,MAX_GAIN};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.V3Soundtracks=api;
})(typeof window!=='undefined'?window:globalThis);
