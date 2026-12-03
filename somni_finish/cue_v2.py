"""Causal research replay policy. No audio or human stimulation here."""
from dataclasses import dataclass, asdict
import math

@dataclass(frozen=True)
class CueParams:
    score_cutoff: float = .65
    max_stage_age_s: int = 29
    post_spindle_s: float = 3.0
    opportunity_expiry_s: float = 8.0
    cooldown_s: int = 30

KINDS = {'spindle_candidate': 'sigma', 'slow_wave_candidate': 'delta'}
ALLOWED = {'spindle_candidate': {'N2', 'N3'}, 'slow_wave_candidate': {'N3'}}
MODES = ('event_only', 'stage_gate', 'full')

class CuePolicy:
    """One independent state machine per ablation. Inputs never include expert labels."""
    def __init__(self, mode='full', params=CueParams()):
        if mode not in MODES: raise ValueError('Unknown policy')
        self.mode, self.p = mode, params
        self.pending = []
        self.next_cue = -math.inf
        self.last_spindle_end = -math.inf
        self.last_t = None

    def update(self, t, micro, stage, legacy):
        if self.last_t is not None and t != self.last_t+1:
            self.pending.clear(); self.last_spindle_end=-math.inf
            self.next_cue=-math.inf
        self.last_t=t
        quality = (len(micro.get('channels',[])) == 2 and len(legacy.get('channels',[])) == 2
                   and all(c.get('status')=='ready' and c.get('quality')=='ok' for c in micro['channels'])
                   and all(c.get('quality')=='ok' for c in legacy['channels']))
        events=[]
        for e in micro.get('events',[]):
            if e.get('kind') not in KINDS or e.get('available_at') != t: continue
            if not (math.isfinite(e['start']) and math.isfinite(e['end']) and e['start']<e['end']<=t): continue
            events.append(dict(e))
        def result(reason, event=None, cue=None):
            return dict(time=t,mode=self.mode,reason=reason,cue=cue,event=event,
                        predicted_stage=stage.get('label'),stage_end=stage.get('end'),
                        stage_score=stage.get('score'),quality_ok=quality,
                        pending=len(self.pending),cooldown_remaining=max(0,self.next_cue-t),
                        delay_from_candidate_end_s=(t-event['end']) if cue and event else None)
        if not quality:
            self.pending.clear()
            return result('quality_or_calibration')
        spindle_ends=[e['end'] for e in events if e['kind']=='spindle_candidate']
        if spindle_ends: self.last_spindle_end=max(self.last_spindle_end,max(spindle_ends))
        if self.mode=='full':
            self.pending=[e for e in self.pending if t-e['end']<=self.p.opportunity_expiry_s]
            self.pending.extend(events)
            self.pending=self.pending[-64:]
        else:
            self.pending=events
        if not self.pending: return result('no_candidate')
        if self.mode!='event_only':
            end, score=stage.get('end'),stage.get('score')
            if end is None or not 0<=t-end<=self.p.max_stage_age_s or stage.get('label') is None:
                self.pending.clear(); return result('stage_unavailable_or_stale')
            if score is None or not math.isfinite(score) or score<self.p.score_cutoff:
                self.pending.clear(); return result('stage_score_below_cutoff')
            self.pending=[e for e in self.pending if stage['label'] in ALLOWED[e['kind']]]
            if not self.pending: return result('stage_not_eligible')
        if t<self.next_cue:
            self.pending.clear(); return result('cooldown')
        # Delay all memory opportunities after a recently completed spindle candidate.
        # This is an engineering test setting, not a measured refractory interval.
        if self.mode=='full' and t-self.last_spindle_end<self.p.post_spindle_s:
            return result('post_spindle_wait')
        # Prioritise a spindle when simultaneous opportunities arise; then newest event.
        event=max(self.pending,key=lambda e:(e['kind']=='spindle_candidate',e['end'],e.get('channel','')))
        self.pending.clear(); self.next_cue=t+self.p.cooldown_s
        return result('eligible',event,KINDS[event['kind']])


def disturbance_monitor(legacy):
    """Preserve evidence, but no new automatic calming intervention."""
    ch=legacy.get('channels',[])
    flagged=[i for i,c in enumerate(ch) if c.get('state') in ('disturbance','rem-like disturbance')]
    return dict(candidate_channels=flagged,legacy_reason=legacy.get('reason'),
                status='candidate_monitor_only' if flagged else 'no_candidate',
                cue=None)
