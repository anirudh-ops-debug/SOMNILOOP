import argparse,csv,json,time,uuid
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np
import psutil
from .data import Recording,REPORTS,CHANNELS,settings,records,config
from .engine import Engine
from .five_state import LiveStages

def flat(obj,prefix=""):
    result={}
    for key,value in obj.items():
        name=prefix+key
        if isinstance(value,dict): result.update(flat(value,name+"_"))
        elif isinstance(value,list): result[name]=json.dumps(value)
        else: result[name]=value
    return result

class Session:
    def __init__(self,path,start,c=None):
        self.r=Recording(path)
        if not 0<=start<self.r.seconds:
            self.r.close()
            raise ValueError("Start must lie inside the recording")
        self.c=c or settings()
        self.engine=Engine(self.c,self.r.fs)
        self.stage_model=LiveStages()
        self.t=self.start=start
        self.rows=[]
        self.acks=[]
        self.id=uuid.uuid4().hex
        self.proc=psutil.Process()
        self.cpu=self.proc.cpu_times()
        self.wall=time.perf_counter()
    def tick(self):
        if self.t>=self.r.seconds: return None
        before=time.perf_counter()
        x,eye,muscle=self.r.chunk(self.t)
        self.t+=1
        event=self.engine.update(self.t,x,eye,muscle)
        event["sleep_stage"]=self.stage_model.step(self.t,x)
        event["recorded_at"]=(self.r.start+timedelta(seconds=self.t)).isoformat()
        event["processing_ms"]=(time.perf_counter()-before)*1000
        event["window_start"]=max(self.start,self.t-self.c["window"])
        saved=dict(event)
        saved["channels"]=[{k:v for k,v in ch.items() if k not in ("raw","filtered","f","psd")} for ch in event["channels"]]
        self.rows.append(saved)
        return event
    def save(self):
        folder=REPORTS/self.id
        folder.mkdir(parents=True,exist_ok=True)
        latency=[row["processing_ms"] for row in self.rows]
        cpu=self.proc.cpu_times()
        summary=dict(updates=len(latency),cues=sum(bool(r["cue"]) for r in self.rows),
                     suppressed=sum(bool(r["proposal"]) and not r["cue"] for r in self.rows),
                     candidate_disturbance_updates=sum(any("disturbance" in ch["state"] for ch in r["channels"]) for r in self.rows),
                     mean_ms=float(np.mean(latency)) if latency else None,
                     median_ms=float(np.median(latency)) if latency else None,
                     p95_ms=float(np.percentile(latency,95)) if latency else None,
                     max_ms=max(latency,default=None),rss_mb=self.proc.memory_info().rss/1048576,
                     process_cpu_percent=100*(cpu.user+cpu.system-self.cpu.user-self.cpu.system)/max(time.perf_counter()-self.wall,.001))
        doc=dict(recording=self.r.path.name,start_second=self.start,channel_order=CHANNELS,
                 recording_start=self.r.start.isoformat(),native_channels=self.r.native,
                 config=self.c,summary=summary,audio=self.acks,updates=self.rows)
        (folder/"session.json").write_text(json.dumps(doc,allow_nan=False),encoding="utf8")
        rows=[]
        for item in self.rows:
            common={k:v for k,v in item.items() if k!="channels"}
            for name,ch in zip(CHANNELS,item["channels"]):
                rows.append(flat(dict(common,channel=name,**ch)))
        with (folder/"session.csv").open("w",newline="",encoding="utf8") as f:
            w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)) or ["time","channel"])
            w.writeheader()
            w.writerows(rows)
        return summary
    def close(self):
        self.r.close()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--start",type=int,default=30600)
    p.add_argument("--seconds",type=int,default=90)
    args=p.parse_args()
    s=Session(records()[Path(config()["recording"]).name],args.start)
    try:
        for _ in range(args.seconds):
            e=s.tick()
            if e is None: break
            print(e["time"],*[ch["state"] for ch in e["channels"]],e["reason"])
        print(s.save())
        print(REPORTS/s.id)
    finally: s.close()
