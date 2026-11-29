import json
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .data import REPORTS,records,config,CHANNELS
from .run import Session
from .engine import BANDS

def extract(path,start,length,name):
    s=Session(path,start)
    rows=[]
    try:
        for _ in range(length):
            e=s.tick()
            if e is None: break
            if e["time"]-start<s.c["window"]:continue
            for n,ch in zip(CHANNELS,e["channels"]):
                row=dict(start_s=e["window_start"],end_s=e["time"],channel=n,quality=ch["quality"])
                for band in BANDS:
                    v=ch.get("relative",{}).get(band)
                    row[band+"_pct"]=v*100 if v is not None else None
                    row[band+"_uv2"]=ch.get("absolute",{}).get(band)
                rows.append(row)
    finally:s.close()
    df=pd.DataFrame(rows)
    REPORTS.mkdir(exist_ok=True,parents=True)
    df.to_csv(REPORTS/name,index=False)
    print(name,len(df),"channel-window rows;",sum(df.quality.eq("ok")),"usable")
    return df

if __name__=="__main__":
    path=records()[Path(config()["recording"]).name]
    extract(path,0,60,"first_minute.csv")
    d=extract(path,30600,300,"five_minutes.csv")
    fig,axes=plt.subplots(2,sharex=True,figsize=(10,5))
    for ax,n in zip(axes,CHANNELS):
        sub=d[d.channel==n]
        ax.plot(sub.end_s,sub[["delta_pct","sigma_pct","beta_pct"]])
        ax.legend(["Delta","Sigma","Beta"]);ax.set_ylabel(n+" (%)")
    axes[-1].set_xlabel("Recording second")
    fig.tight_layout();fig.savefig(REPORTS/"five_minute_band_trends.png",dpi=150);plt.close(fig)
    print(REPORTS/"five_minute_band_trends.png")
