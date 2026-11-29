"""Portable first-pair setup for a teammate running from the project root."""
import json,shutil
from urllib.request import urlopen
from .data import ROOT,CHANNELS

files={"recording":("data/raw/SC4001E0-PSG.edf",48338048),
       "reference":("data/annotations/SC4001EC-Hypnogram.edf",4620)}
cfg={"eeg_channels":CHANNELS,"expected_eeg_hz":100,"window_seconds":5,"update_seconds":1}
for key,(relative,size) in files.items():
    path=ROOT/relative
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.is_file() or path.stat().st_size!=size:
        part=path.with_suffix(".part")
        with urlopen("https://physionet.org/files/sleep-edfx/1.0.0/sleep-cassette/"+path.name,timeout=90) as response,part.open("wb") as out:
            shutil.copyfileobj(response,out)
        if part.stat().st_size!=size: raise ValueError("Incomplete download")
        part.replace(path)
    cfg[key]=relative
    print(path)
dest=ROOT/"config.json"
if not dest.exists(): dest.write_text(json.dumps(cfg,indent=2))
