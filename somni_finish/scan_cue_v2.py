"""Compare frozen candidate policies on demo participant only; no expert input to decisions."""
import argparse,csv,json,time
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import numpy as np
from .data import Recording,records,reference,REPORTS,config,settings
from .engine import Engine
from .micro_v2 import MicroDetector,Params
from .cue_v2 import CuePolicy,CueParams,MODES,ALLOWED,disturbance_monitor
from .stage_context_v2 import load_stage_context
from .scan_micro_v2 import label


def scan(name,start,seconds,version):
    if name[:5]!='SC400': raise ValueError('Only development participant 00 is permitted in this batch')
    path=records()[name]; ref=reference(path); r=Recording(path)
    params=CueParams(); micro_params=Params(); cfg=settings()
    counts={m:Counter() for m in ('legacy',)+MODES}; reasons={m:Counter() for m in counts}
    cues=[]; lat=[]; n=0; disturbance=Counter(); stages=Counter()
    try:
        if start<0 or start>=r.seconds or seconds<=0: raise ValueError('Invalid start or duration')
        context,provenance=load_stage_context(version)
        micro=MicroDetector(micro_params); legacy=Engine(cfg,r.fs)
        policies={m:CuePolicy(m,params) for m in MODES}
        for t in range(start,min(start+seconds,r.seconds)):
            tic=time.perf_counter(); x,eye,emg=r.chunk(t); end=t+1
            old=legacy.update(end,x,eye,emg); frame=micro.update(end,x); stage=context.step(end,x)
            ds=disturbance_monitor(old)
            decisions={m:p.update(end,frame,stage,old) for m,p in policies.items()}
            lat.append((time.perf_counter()-tic)*1000); n+=1
            # Retrospective annotation occurs only AFTER all decisions above.
            expert=label(ref,end-.01,end)
            stages[expert]+=1; disturbance[ds['status']]+=1
            decisions['legacy']=dict(cue=old['cue'],reason=old['reason'],event=None,
                                     predicted_stage=stage.get('label'),stage_end=stage.get('end'),stage_score=stage.get('score'))
            for mode,d in decisions.items():
                reasons[mode][d['reason']]+=1
                cue=d.get('cue')
                if not cue: continue
                counts[mode]['all_cues']+=1
                counts[mode]['cue_'+cue]+=1
                event=d.get('event') or {}
                if cue in ('sigma','delta'):
                    counts[mode]['memory_demo_cues']+=1
                    kind='spindle_candidate' if cue=='sigma' else 'slow_wave_candidate'
                    if expert in ('Awake','N1','N2','N3','REM'):
                        counts[mode]['scored_memory_cues']+=1
                        if expert not in ALLOWED[kind]: counts[mode]['outside_proposed_stage_policy']+=1
                    else: counts[mode]['unscored_memory_cues']+=1
                row=dict(mode=mode,time=end,cue=cue,expert_stage_at_decision=expert,
                         predicted_stage=d.get('predicted_stage'),stage_end=d.get('stage_end'),stage_score=d.get('stage_score'),
                         event_kind=event.get('kind'),event_channel=event.get('channel'),event_start=event.get('start'),
                         event_end=event.get('end'),event_available_at=event.get('available_at'),
                         delay_from_candidate_end_s=d.get('delay_from_candidate_end_s'))
                cues.append(row)
            if n%300==0: print(f'{n}/{seconds}s, eligible events: '+str({k:v['all_cues'] for k,v in counts.items()}),flush=True)
    finally: r.close()
    folder=REPORTS/'v2_cue'/f'{Path(name).stem}_{start}_{seconds}_{version}'; folder.mkdir(parents=True,exist_ok=True)
    fields=list(cues[0]) if cues else ['mode','time','cue','expert_stage_at_decision','predicted_stage']
    with (folder/'cues.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader();w.writerows(cues)
    result=dict(recording=name,start=start,processed_seconds=n,model=provenance,policy=asdict(params),micro=asdict(micro_params),
        legacy_settings=cfg,expert_stage_seconds=dict(stages),disturbance_updates=dict(disturbance),
        modes={m:dict(counts={k:counts[m][k] for k in ('all_cues','cue_sigma','cue_delta','cue_calming','memory_demo_cues','scored_memory_cues','outside_proposed_stage_policy','unscored_memory_cues')},reasons=dict(reasons[m])) for m in counts},
        joint_processing_ms=dict(mean=float(np.mean(lat)),p95=float(np.percentile(lat,95))),
        limitation='Development replay only. Candidate events not independently annotated. Stage scores uncalibrated. Stage-policy agreement is not clinical accuracy. Delay measured from filtered candidate end, not a verified spindle refractory period. No audio, intervention or phase-targeting in this scan. Joint latency includes all four policies, not browser or speaker latency.')
    (folder/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf8')
    print(json.dumps(result['modes'],indent=2)); print(folder)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--record');p.add_argument('--start',type=int,default=30600);p.add_argument('--seconds',type=int,default=900);p.add_argument('--model',choices=['v1','v2'],required=True);a=p.parse_args()
    scan(a.record or Path(config()['recording']).name,a.start,a.seconds,a.model)
