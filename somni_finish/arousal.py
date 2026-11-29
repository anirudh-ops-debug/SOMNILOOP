"""Score existing expert and detector onset lists from the same scored interval."""
import argparse,csv,json,math
from statistics import median

def load(path,duration):
    with open(path,newline="",encoding="utf-8-sig") as f:
        values=sorted(float(r["onset_s"]) for r in csv.DictReader(f))
    if any(not 0<=v<duration for v in values):raise ValueError("Onset outside scored interval")
    return values

def match(expert,pred,tol,duration):
    i=j=0
    delays=[]
    while i<len(expert) and j<len(pred):
        diff=pred[j]-expert[i]
        if diff < -tol:j+=1
        elif diff > tol:i+=1
        else:
            delays.append(diff)
            i+=1
            j+=1
    tp=len(delays)
    return dict(matches=tp,FP=len(pred)-tp,FN=len(expert)-tp,
                precision=tp/len(pred) if pred else None,recall=tp/len(expert) if expert else None,
                false_alarms_per_hour=(len(pred)-tp)*3600/duration,
                median_signed_onset_delay_s=median(delays) if delays else None)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("expert");p.add_argument("predicted")
    p.add_argument("--duration",required=True,type=float)
    p.add_argument("--tolerance",default=5,type=float)
    a=p.parse_args()
    if not math.isfinite(a.duration) or a.duration<=0 or not math.isfinite(a.tolerance) or a.tolerance<0:p.error("Invalid duration/tolerance")
    print(json.dumps(match(load(a.expert,a.duration),load(a.predicted,a.duration),a.tolerance,a.duration),indent=2))
