const assert=require('node:assert/strict');
const {renderTrack,TRACKS,RATE,LOOP,MAX_GAIN}=require('./v3_audio.js');
const fingerprints=new Set();
for(const id of Object.keys(TRACKS)){
  const a=renderTrack(id),b=renderTrack(id);
  assert.equal(a.length,RATE*LOOP);
  let peak=0,energy=0,hash=0;
  for(let i=0;i<a.length;i++){
    assert(Number.isFinite(a[i]));assert.equal(a[i],b[i]);
    peak=Math.max(peak,Math.abs(a[i]));energy+=a[i]*a[i];
    hash=(Math.imul(hash,31)+Math.round(a[i]*100000))|0;
  }
  assert(peak<=.851&&energy>0);fingerprints.add(hash);
  console.log('PASS:',id,'duration',LOOP,'peak',peak.toFixed(3));
}
assert.equal(fingerprints.size,Object.keys(TRACKS).length);
assert(MAX_GAIN<=.06);assert.throws(()=>renderTrack('unknown'));
console.log('All original soundtrack synthesis checks passed.');
