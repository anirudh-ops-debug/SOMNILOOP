"""SomniLoop five-class EEG baseline. One decision per complete aligned 30 seconds."""
from collections import deque
import json
from pathlib import Path
import numpy as np
from scipy.signal import welch
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import confusion_matrix, classification_report
import joblib
from .data import CHANNELS, REPORTS, records, reference

LABELS = ["Awake","N1","N2","N3","REM"]
MAP = {"W":"Awake","1":"N1","2":"N2","3":"N3","4":"N3","R":"REM"}
DIR = REPORTS / "somniloop_five_state"
MODEL = DIR / "model.joblib"

def features(epochs):
    # epoch x channel x samples; six subwindows summarize within-epoch variation.
    x = np.asarray(epochs,dtype=float).reshape(-1,2,6,500)
    finite = np.isfinite(x).all(axis=(1,2,3))
    x = np.where(np.isfinite(x),x,0.)
    good = finite & (x.std(axis=(2,3)).min(axis=1)>.5)
    f,p = welch(x,fs=100,nperseg=200,noverlap=100,axis=-1)
    quantities=[]
    for lo,hi in [(.5,4),(4,8),(8,12),(11,16),(13,30),(30,40),(.5,40)]:
        inside=(f>=lo)&(f<=hi)
        y=p[...,inside]
        power=.25*(y[...,:-1]+y[...,1:]).sum(axis=-1)
        quantities.append(np.log(np.maximum(power,1e-12)))
    feat=[]
    for v in quantities+[(v-quantities[-1]) for v in quantities[:-1]]:
        feat.extend([v.mean(axis=2),v.std(axis=2)])
    return np.concatenate(feat,axis=1),good

def sample_record(path):
    import mne
    intervals=reference(path)
    feats=[]; labels=[]; total=0
    with mne.io.read_raw_edf(path,include=CHANNELS,verbose="ERROR") as r:
        if r.info["sfreq"]!=100:raise ValueError("Expected 100 Hz EEG")
        count=r.n_times//3000
        cursor=0
        for first in range(0,count,48):
            last=min(count,first+48)
            raw=r.get_data(picks=CHANNELS,start=first*3000,stop=last*3000,units="uV")
            xs,ok=features(raw.reshape(2,-1,3000).transpose(1,0,2))
            for i in range(last-first):
                a=(first+i)*30
                while cursor<len(intervals) and intervals[cursor][1]<=a:cursor+=1
                if cursor==len(intervals):continue
                start,end,s=intervals[cursor]
                if s in MAP and start<=a and end>=a+30:
                    total+=1
                    if ok[i]:feats.append(xs[i]);labels.append(MAP[s])
    if not labels: raise ValueError(f"No eligible labeled epochs: {path.name}")
    return np.stack(feats),np.asarray(labels),total

def train():
    source=records()
    def cohort(subject):
        paths=[p for n,p in source.items() if n[3:5]==subject]
        if not paths:raise ValueError("Missing participant "+subject+" in configured PSG folder")
        parts=[]
        for p in paths:
            print("Processing",p.name,flush=True);parts.append(sample_record(p))
        return np.concatenate([a for a,b,c in parts]),np.concatenate([b for a,b,c in parts]),sum(c for a,b,c in parts)
    x,y,_=cohort("01")
    counts={k:int((y==k).sum()) for k in LABELS}
    if not all(counts.values()):raise ValueError("Missing training class: "+str(counts))
    model=ExtraTreesClassifier(n_estimators=96,min_samples_leaf=3,class_weight="balanced",random_state=42,n_jobs=1)
    model.fit(x,y)
    v,target,total=cohort("02")
    pred=model.predict(v)
    report=dict(training_subject="01",evaluation_subject="02",stage_order=LABELS,training_counts=counts,
                evaluated_epochs=len(target),scored_epochs=total,coverage=len(target)/total,
                confusion_matrix=confusion_matrix(target,pred,labels=LABELS).tolist(),
                scores=classification_report(target,pred,labels=LABELS,output_dict=True,zero_division=0))
    DIR.mkdir(parents=True,exist_ok=True)
    tmp=MODEL.with_suffix(".tmp");joblib.dump(model,tmp);tmp.replace(MODEL)
    (DIR/"evaluation.json").write_text(json.dumps(report,indent=2))
    print("PASS: trained all five classes.",counts)
    print("Participant 02 macro F1:",round(report["scores"]["macro avg"]["f1-score"],3))
    print(DIR/"evaluation.json")

class LiveStages:
    def __init__(self):
        self.model=joblib.load(MODEL) if MODEL.is_file() else None
        self.buffer=deque(maxlen=30)
        self.last=None
    def step(self,end,chunk):
        self.buffer.append(chunk)
        if self.model is None:return {"label":None,"status":"Model needs training"}
        if end%30==0 and len(self.buffer)==30:
            xs,ok=features(np.concatenate(self.buffer,axis=1)[None,...])
            label=str(self.model.predict(xs)[0]) if ok[0] else None
            self.last=dict(label=label,start=end-30,end=end,status="Completed epoch" if label else "Invalid or flat EEG")
        return self.last or {"label":None,"status":"Collecting a full 30-second epoch"}
if __name__=="__main__":train()
