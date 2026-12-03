"""Replay candidates on development/demo EEG only; expert labels used after detection."""
import argparse, csv, json
from collections import Counter
from pathlib import Path
from dataclasses import asdict
from .data import Recording, records, reference, REPORTS, config
from .micro_v2 import MicroDetector, Params

MAP={'W':'Awake','1':'N1','2':'N2','3':'N3','4':'N3','R':'REM'}

def label(ref,a,b):
    for l,r,s in ref:
        if l<=a and r>=b: return MAP.get(s,'Unscored')
        if l>a: break
    return 'Mixed/unscored'

def scan(name,start,seconds):
    if name[:5]!='SC400': raise ValueError('Batch 2 development scan is restricted to participant 00; do not inspect final-test participants.')
    path=records()[name]; ref=reference(path); r=Recording(path)
    if start<0 or start>=r.seconds or seconds<=0:
        r.close(); raise ValueError('Invalid start or duration')
    params=Params(); detector=MicroDetector(params); events=[]; exposure=Counter(); quality=Counter(); n=0
    try:
        for t in range(start,min(start+seconds,r.seconds)):
            x,_,_=r.chunk(t); frame=detector.update(t+1,x); n+=1
            for c in frame['channels']:
                stage=label(ref,t,t+1)
                quality[c['status']+':'+c['quality']]+=1
                if c['status']=='ready': exposure[(c['channel'],stage)]+=1
            for e in frame['events']:
                e=dict(e,expert_stage=label(ref,e['start'],e['end']),recording=name)
                events.append(e)
            if n%300==0: print(f'{n}/{seconds} seconds processed; {len(events)} channel-events',flush=True)
    finally: r.close()
    counts=Counter((e['channel'],e['expert_stage'],e['kind']) for e in events)
    distribution=[]
    for (ch,stage),secs in sorted(exposure.items()):
        for kind in ('spindle_candidate','slow_wave_candidate'):
            count=counts[ch,stage,kind]
            distribution.append(dict(channel=ch,expert_stage=stage,kind=kind,ready_seconds=secs,count=count,events_per_minute=60*count/secs))
    folder=REPORTS/'v2_micro'/f'{Path(name).stem}_{start}_{seconds}'; folder.mkdir(parents=True,exist_ok=True)
    fields=sorted({k for e in events for k in e}) or ['kind','channel','start','end','available_at','expert_stage']
    with (folder/'events.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(events)
    result=dict(recording=name,start=start,processed_seconds=n,parameters=asdict(params),channel_events=len(events),
      counts=dict(Counter(e['kind'] for e in events)),quality_channel_seconds=dict(quality),distribution=distribution,
      mixed_or_unscored_events=sum(e['expert_stage'] in ('Mixed/unscored','Unscored') for e in events),
      limitation='Candidate events on filtered scalp EEG; no expert event labels, no clinical precision/recall. Counts are per channel, not unique physiological events. One-second availability includes causal filtering and event completion delay. Expert stages used retrospectively only. EEG-only quality screening.')
    (folder/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf8')
    print(json.dumps({k:result[k] for k in ('recording','processed_seconds','counts','quality_channel_seconds')},indent=2)); print(folder)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--record',default=None); p.add_argument('--start',type=int,default=30600); p.add_argument('--seconds',type=int,default=900); a=p.parse_args()
    scan(a.record or Path(config()['recording']).name,a.start,a.seconds)
