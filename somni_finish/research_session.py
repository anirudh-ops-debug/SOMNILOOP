"""Integrated live replay. Expert annotations never enter the cue policy."""
from dataclasses import asdict
from datetime import timedelta
import time, uuid
import psutil
from .run import Session
from .data import Recording, settings
from .engine import Engine
from .micro_v2 import MicroDetector, Params
from .cue_v2 import CuePolicy, CueParams, disturbance_monitor
from .stage_context_v2 import load_stage_context

class ResearchSession(Session):
    def __init__(self, path, start, version='v2'):
        self.context, self.provenance = load_stage_context(version)
        self.r = Recording(path)
        if not 0 <= start < self.r.seconds:
            self.r.close()
            raise ValueError('Start must lie inside the recording')
        self.c = settings()
        self.engine = Engine(self.c, self.r.fs)
        self.micro = MicroDetector(Params())
        self.policy = CuePolicy('full', CueParams())
        self.c = dict(self.c, research=dict(model=self.provenance, policy=asdict(CueParams()), micro=asdict(Params())))
        self.t = self.start = start
        self.rows, self.acks = [], []
        self.id = uuid.uuid4().hex
        self.proc = psutil.Process(); self.cpu = self.proc.cpu_times(); self.wall = time.perf_counter()
    def tick(self):
        if self.t >= self.r.seconds: return None
        before = time.perf_counter()
        x, eye, emg = self.r.chunk(self.t); self.t += 1
        old = self.engine.update(self.t, x, eye, emg)
        micro = self.micro.update(self.t, x)
        stage = self.context.step(self.t, x)
        decision = self.policy.update(self.t, micro, stage, old)
        event = dict(old, cue=decision['cue'], reason=decision['reason'],
                     proposal=decision['cue'] or ('candidate' if micro['events'] or decision['pending'] else None),
                     cooldown=decision['cooldown_remaining'],
                     legacy=dict(cue=old['cue'], reason=old['reason'], proposal=old['proposal']),
                     micro=micro, policy=decision, sleep_stage=stage, disturbance=disturbance_monitor(old),
                     recorded_at=(self.r.start+timedelta(seconds=self.t)).isoformat(),
                     window_start=max(self.start,self.t-self.c['window']))
        event['processing_ms']=(time.perf_counter()-before)*1000
        saved=dict(event)
        saved['channels']=[{k:v for k,v in c.items() if k not in ('raw','filtered','f','psd')} for c in event['channels']]
        self.rows.append(saved)
        return event
