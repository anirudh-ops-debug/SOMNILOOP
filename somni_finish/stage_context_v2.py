"""Completed aligned epochs, model provenance and uncalibrated tree score."""
from collections import deque
from pathlib import Path
import hashlib
import json
import numpy as np


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

class StageContext:
    def __init__(self, model, feature_fn, source):
        self.model,self.feature_fn,self.source=model,feature_fn,source
        self.buf=deque(maxlen=30); self.last_t=None; self.last=None
    def step(self,t,x):
        if self.last_t is not None and t!=self.last_t+1:
            self.buf.clear(); self.last=None
        self.last_t=t
        self.buf.append(np.asarray(x))
        if t%30==0 and len(self.buf)==30:
            xx,good=self.feature_fn(np.concatenate(self.buf,axis=1)[None,...])
            label=score=None
            if good[0]:
                prob=self.model.predict_proba(xx)[0]; i=int(np.argmax(prob))
                label=str(self.model.classes_[i]); score=float(prob[i])
            self.last=dict(label=label,score=score,start=t-30,end=t,
                           status='completed' if label else 'invalid_epoch',model=self.source)
        return self.last or dict(label=None,score=None,end=None,status='collecting',model=self.source)


def load_stage_context(version):
    import joblib
    from .five_state import MODEL,features
    from .data import REPORTS
    if version=='v1': path=MODEL
    elif version=='v2':
        folder=REPORTS/'v2_staging'; path=folder/'selected.joblib'
        lock=json.loads((folder/'frozen.json').read_text(encoding='utf8'))
        if digest(path)!=lock['model_sha256']: raise ValueError('V2 model hash does not match frozen model')
    else: raise ValueError('Choose v1 or v2')
    model=joblib.load(path)
    return StageContext(model,features,version),dict(version=version,path=str(path),sha256=digest(path))
