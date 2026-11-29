import json
from pathlib import Path
from datetime import datetime
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPORTS = ROOT / "reports" / "somniloop"
CHANNELS = ["EEG Fpz-Cz", "EEG Pz-Oz"]

def config():
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))

def settings():
    return json.loads((HERE / "settings.json").read_text())

def records():
    first = (ROOT / config()["recording"]).resolve()
    if not first.is_file():
        raise FileNotFoundError(first)
    return {p.name: p for p in sorted(first.parent.glob("SC*-PSG.edf"))}

def header(path):
    with path.open("rb") as f:
        h = f.read(256)
        d,m,y = map(int,h[168:176].decode().split("."))
        start = datetime(1900+y if y>=85 else 2000+y,m,d,*map(int,h[176:184].decode().split(".")))
        n = int(h[252:256])
        labels = [f.read(16).decode().strip() for _ in range(n)]
        f.seek(80*n,1)
        units = [f.read(8).decode("latin1").strip() for _ in range(n)]
        f.seek((8*4+80)*n,1)
        samples = [int(f.read(8)) for _ in range(n)]
        period = float(h[244:252])
    return start, {k: (s/period if period else None,u) for k,s,u in zip(labels,samples,units)}

def reference(path):
    import mne
    c = config()
    if path.resolve() == (ROOT/c["recording"]).resolve():
        hyp = ROOT/c["reference"]
    else:
        matches = list(path.parent.glob(path.name[:6]+"*-Hypnogram.edf"))
        if len(matches)!=1:
            raise ValueError(f"Expected one hypnogram for {path.name}, found {len(matches)}")
        hyp = matches[0]
    delta = (header(hyp)[0]-header(path)[0]).total_seconds()
    ann = mne.read_annotations(hyp)
    return [[float(t+delta),float(t+delta+d),str(s).removeprefix("Sleep stage ")]
            for t,d,s in zip(ann.onset,ann.duration,ann.description)]

class Recording:
    def __init__(self,path):
        import mne
        self.path = path
        self.start, self.native = header(path)
        if any(self.native[c][0]!=100 for c in CHANNELS):
            raise ValueError("Expected native 100 Hz EEG on both SC channels")
        self.eog = next((x for x in self.native if "EOG" in x.upper()),None)
        self.emg = next((x for x in self.native if "EMG" in x.upper()),None)
        self.names = CHANNELS + ([self.eog] if self.eog else [])
        self.raw = mne.io.read_raw_edf(path,include=self.names,preload=False,verbose="ERROR")
        self.aux = None
        if self.emg:
            self.aux = mne.io.read_raw_edf(path,include=[self.emg],preload=False,verbose="ERROR")
        self.fs = int(self.raw.info["sfreq"])
        self.seconds = int(self.raw.n_times/self.fs)
    def chunk(self,t):
        x = self.raw.get_data(picks=self.names,start=t*self.fs,stop=(t+1)*self.fs)*1e6
        emg = None
        if self.aux is not None:
            hz = self.aux.info["sfreq"]
            a,b = round(t*hz),round((t+1)*hz)
            if b>a:
                emg = float(np.mean(np.abs(self.aux.get_data(start=a,stop=b))))
        return x[:2], x[2] if self.eog else None, emg
    def close(self):
        self.raw.close()
        if self.aux is not None: self.aux.close()
