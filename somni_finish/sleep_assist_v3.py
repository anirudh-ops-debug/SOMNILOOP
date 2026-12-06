"""Experimental replay/synthetic controller. Not a clinical intervention."""
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class Sample:
    t: int
    quality: bool
    candidate: bool
    stage: str | None
    score: float | None
    age: int | None
    delta: float | None = None
    beta: float | None = None
    gamma: float | None = None

def from_v2(frame):
    channels = frame.get('channels', [])
    stage = frame.get('sleep_stage', {})
    end = stage.get('end')
    quality = (len(channels) == 2 and
               all(c.get('quality') == 'ok' and c.get('state') not in
                   ('calibrating', 'unavailable') for c in channels))
    def mean_band(b):
        v = [c.get('relative', {}).get(b) for c in channels]
        return sum(v)/2 if len(v)==2 and all(x is not None and isfinite(x) for x in v) else None
    return Sample(frame['time'], quality,
                  frame.get('disturbance', {}).get('status') == 'candidate_monitor_only',
                  stage.get('label'), stage.get('score'),
                  frame['time']-end if end is not None else None,
                  mean_band('delta'), mean_band('beta'), mean_band('gamma'))

class SleepAssist:
    """Bounded virtual cue, post-cue observation, cooldown; no audio side effects."""
    def __init__(self):
        self.state = 'monitoring'
        self.last_t = None
        self.streak = self.clear = 0
        self.started = self.observation = None
        self.until = 0
        self.count = 0

    def update(self, s):
        prior = self.state
        contiguous = self.last_t is None or s.t == self.last_t + 1
        self.last_t = s.t
        eligible = (s.quality and s.stage in ('N1','N2','N3','REM')
                    and s.score is not None and isfinite(s.score) and .65 <= s.score <= 1
                    and s.age is not None and 0 <= s.age <= 29)
        reason = 'monitoring'
        outcome = None
        if not contiguous or not eligible:
            self.streak = self.clear = 0
            if self.state in ('assisting','observing'):
                outcome = 'aborted_context_or_quality'
                self.until = s.t + 30
                self.state = 'cooldown'
            reason = 'withheld_discontinuity' if not contiguous else 'withheld_quality_or_sleep_context'
        elif self.state == 'assisting':
            if s.t - self.started >= 10:
                self.state = 'observing'
                self.observation = s.t
                self.clear = 0
                reason = 'bounded_cue_finished'
            else:
                reason = 'virtual_audio_active'
        elif self.state == 'observing':
            self.clear = self.clear + 1 if not s.candidate else 0
            if self.clear >= 5 or s.t - self.observation >= 20:
                outcome = 'flag_cleared' if self.clear >= 5 else 'flag_persistent_or_inconclusive'
                self.state = 'cooldown'
                self.until = s.t + 30
                reason = 'observation_finished'
            else:
                reason = 'observing_candidate_flag'
        elif self.state == 'cooldown' and s.t < self.until:
            reason = 'cooldown'
        else:
            self.state = 'monitoring'
            self.streak = self.streak + 1 if s.candidate else 0
            if self.streak >= 3:
                self.state = 'assisting'
                self.started = s.t
                self.count += 1
                self.streak = 0
                reason = 'persistent_candidate_virtual_intervention'
            elif self.streak:
                reason = 'confirming_candidate'
        return dict(time=s.t, state=self.state, previous=prior, reason=reason,
                    virtual_audio=self.state=='assisting', outcome=outcome,
                    count=self.count, cooldown=max(0,self.until-s.t),
                    eligible=eligible)

def synthetic(name):
    if name not in ('stable','clears','persistent','artifact'):
        raise ValueError('Unknown synthetic scenario')
    for t in range(1,91):
        flag = name!='stable' and t>=10 and (name!='clears' or t<24)
        quality = not (name=='artifact' and 15<=t<=30)
        yield Sample(t,quality,flag,'N2',.85,t%30,
                     .22 if flag else .55,.28 if flag else .10,.12 if flag else .03)
