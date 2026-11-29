"""Participant-disjoint N3 proxy evaluation on Sleep Cassette."""
import argparse,json,hashlib
from pathlib import Path
from collections import defaultdict
from sklearn.metrics import confusion_matrix,accuracy_score,precision_recall_fscore_support
import numpy as np
from .data import REPORTS,Recording,reference,settings,records
from .engine import Engine

# Fixed before inspecting outcomes. All nights of each person share a split.
SPLITS={"development":["00"],"validation":["01","02"],"test":["03","04"]}
VARIANTS={"primary":{},"static":{"adaptive":False},"single":{"strict":False},
          "no_screen":{"screen":False},"long_window":{"window":10},
          "long_segment":{"segment":4},"cooldown60":{"cooldown":60}}

def metrics(truth,pred):
    if not truth: return {"epochs":0,"metrics":None}
    tn,fp,fn,tp=map(int,confusion_matrix(truth,pred,labels=[0,1]).ravel())
    p,r,f,_=precision_recall_fscore_support(truth,pred,labels=[1],average=None,zero_division=0)
    return dict(epochs=len(truth),N3_epochs=tp+fn,confusion_matrix=[[tn,fp],[fn,tp]],
                accuracy=float(accuracy_score(truth,pred)),precision=float(p[0]) if tp+fp else None,
                recall=float(r[0]) if tp+fn else None,F1=float(f[0]) if tp+fn+fp else None,FP=fp,FN=fn)

def analyze(path,variants,limit):
    rec=Recording(path)
    try:
        spans=reference(path)
        engines={v:Engine(dict(settings(),**VARIANTS[v])) for v in variants}
        out={v:dict(truth=[],pred=[],cue_count=0,scored=0,abstained=0,detected_delays=[]) for v in variants}
        votes=defaultdict(list)
        end=rec.seconds if limit==0 else min(limit,rec.seconds)
        refidx=0
        for t in range(end):
            x,eye,muscle=rec.chunk(t)
            end_s=t+1
            epoch_start=(t//30)*30
            while refidx<len(spans) and spans[refidx][1]<=epoch_start: refidx+=1
            ann=spans[refidx] if refidx<len(spans) else None
            label=ann[2] if ann and ann[0]<=epoch_start and ann[1]>=epoch_start+30 else None
            for v,engine in engines.items():
                e=engine.update(end_s,x,eye,muscle)
                a=out[v]
                a["cue_count"]+=int(bool(e["cue"]))
                if end_s-engine.c["window"]>=epoch_start:
                    ch=e["channels"]
                    good=all(z["quality"]=="ok" and z["state"]!="calibrating" for z in ch)
                    if good:
                        positive=[z["relative"]["delta"]>=z["delta_threshold"] for z in ch]
                        yes=all(positive) if engine.c["strict"] else any(positive)
                        votes[v].append((end_s,yes))
                if end_s%30==0:
                    if label in ("1","2","3","4","W","R"):
                        a["scored"]+=1
                        if len(votes[v]) >= (31-engine.c["window"]+1)//2:
                            yes=sum(int(s) for _,s in votes[v])>len(votes[v])/2
                            a["truth"].append(int(label in ("3","4")))
                            a["pred"].append(int(yes))
                            if yes and label in ("3","4"):
                                a["detected_delays"].append(next(q for q,s in votes[v] if s)-epoch_start)
                        else: a["abstained"]+=1
                    votes[v].clear()
            if end_s%3600==0: print(path.name,end_s,"recording seconds",flush=True)
        return out
    finally: rec.close()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("split",choices=SPLITS)
    p.add_argument("--ablate",action="store_true")
    p.add_argument("--seconds",type=int,default=0,help="Prefix per recording for smoke runs only")
    args=p.parse_args()
    if args.seconds<0 or (args.split=="test" and (args.ablate or args.seconds)):
        p.error("Use fixed primary settings and full recordings for the final test.")
    REPORTS.mkdir(parents=True,exist_ok=True)
    inventory=records()
    cohort=SPLITS[args.split]
    chosen=[path for name,path in inventory.items() if name[3:5] in cohort]
    if {p.name[3:5] for p in chosen}!=set(cohort): raise ValueError("Missing participant in configured Sleep Cassette folder")
    variants=list(VARIANTS) if args.ablate else ["primary"]
    settings_used={v:dict(settings(),**VARIANTS[v]) for v in variants}
    signature=hashlib.sha256(json.dumps(settings_used,sort_keys=True).encode()).hexdigest()
    report=dict(split=args.split,subjects=cohort,recordings=[p.name for p in chosen],prefix_seconds=args.seconds,
                settings=settings_used,settings_sha256=signature,participant_results={},pooled={})
    combined=defaultdict(lambda:defaultdict(list))
    for path in chosen:
        print("Evaluating",path.name,flush=True)
        for v,row in analyze(path,variants,args.seconds).items():
            combined[v][path.name[3:5]].append(row)
    def summarize(rows):
        truth=[i for r in rows for i in r["truth"]]
        pred=[i for r in rows for i in r["pred"]]
        delays=[i for r in rows for i in r["detected_delays"]]
        scored=sum(r["scored"] for r in rows)
        return dict(metrics(truth,pred),scored_reference_epochs=scored,coverage=len(truth)/scored if scored else None,
                    abstained=sum(r["abstained"] for r in rows),cues=sum(r["cue_count"] for r in rows),
                    median_first_positive_seconds_in_true_positive_epoch=float(np.median(delays)) if delays else None)
    for v,groups in combined.items():
        report["participant_results"][v]={k:summarize(rows) for k,rows in groups.items()}
        report["pooled"][v]=summarize([r for rows in groups.values() for r in rows])
    name="validation-"+args.split+("-smoke" if args.seconds else "")+("-ablation" if args.ablate else "")+".json"
    file=REPORTS/name
    tmp=file.with_suffix(".part")
    tmp.write_text(json.dumps(report,indent=2))
    tmp.replace(file)
    print(json.dumps(report["pooled"],indent=2)); print(file)
if __name__=="__main__":main()
