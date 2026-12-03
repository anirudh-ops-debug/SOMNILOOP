import numpy as np
from .cue_v2 import CuePolicy, disturbance_monitor
from .stage_context_v2 import StageContext

def m(t,kind=None,end=None,quality='ok'):
    e=t-.25 if end is None else end
    return {'channels':[{'status':'ready','quality':quality}]*2,'events':[] if kind is None else [{'kind':kind,'start':e-1,'end':e,'available_at':t,'channel':'EEG Fpz-Cz'}]}

def st(t,label='N2',score=.8): return dict(label=label,end=t,score=score)

def old(quality='ok',state='stable'):
    return {'channels':[{'quality':quality,'state':state}]*2,'reason':'no trigger'}

def test_stage_is_required_but_detection_is_independent():
    event=m(27,'spindle_candidate'); stage={'label':None,'end':None,'score':None}
    assert CuePolicy('event_only').update(27,event,stage,old())['cue']=='sigma'
    assert CuePolicy().update(27,event,stage,old())['reason']=='stage_unavailable_or_stale'

def test_stage_gate_awake_and_low_score():
    for label,score,reason in [('Awake',.9,'stage_not_eligible'),('N2',.5,'stage_score_below_cutoff')]:
        assert CuePolicy().update(30,m(30,'spindle_candidate'),st(30,label,score),old())['reason']==reason

def test_wait_then_cooldown():
    p=CuePolicy(); s=st(30)
    assert p.update(30,m(30,'spindle_candidate'),s,old())['reason']=='post_spindle_wait'
    for t in (31,32): assert p.update(t,m(t),s,old())['cue'] is None
    d=p.update(33,m(33),s,old()); assert d['cue']=='sigma' and d['delay_from_candidate_end_s']>=3
    assert p.update(34,m(34,'spindle_candidate'),s,old())['reason']=='cooldown'

def test_slow_candidate_requires_n3_in_full_policy():
    assert CuePolicy().update(30,m(30,'slow_wave_candidate'),st(30),old())['reason']=='stage_not_eligible'
    assert CuePolicy().update(30,m(30,'slow_wave_candidate'),st(30,'N3'),old())['cue']=='delta'

def test_quality_cancels_pending():
    p=CuePolicy(); s=st(30)
    p.update(30,m(30,'spindle_candidate'),s,old())
    assert p.update(31,m(31,quality='amplitude'),s,old())['reason']=='quality_or_calibration'
    assert p.update(32,m(32),s,old())['cue'] is None

def test_future_stale_and_discontinuity():
    for end in (31,0):
        assert CuePolicy().update(30,m(30,'slow_wave_candidate'),st(end,'N3'),old())['reason']=='stage_unavailable_or_stale'
    p=CuePolicy(); p.update(30,m(30,'spindle_candidate'),st(30),old())
    assert p.update(34,m(34),st(30),old())['cue'] is None
    assert CuePolicy().update(30,m(30,'slow_wave_candidate',end=31),st(30,'N3'),old())['reason']=='no_candidate'

def test_new_spindle_delays_pending():
    p=CuePolicy(); s=st(30)
    p.update(30,m(30,'spindle_candidate'),s,old())
    p.update(31,m(31),s,old());p.update(32,m(32,'spindle_candidate'),s,old())
    assert p.update(33,m(33),s,old())['reason']=='post_spindle_wait'
    assert p.update(34,m(34),s,old())['cue'] is None
    assert p.update(35,m(35),s,old())['cue']=='sigma'

def test_stage_change_rechecked():
    p=CuePolicy();p.update(59,m(59,'spindle_candidate'),st(30),old())
    assert p.update(60,m(60),st(60,'Awake'),old())['reason']=='stage_not_eligible'

def test_disturbance_never_automatic_audio():
    d=disturbance_monitor(old(state='disturbance')); assert d['candidate_channels']==[0,1] and d['cue'] is None

def test_stage_alignment_and_scores():
    class Model:
        classes_=np.array(['N2','N3'])
        def predict_proba(self,x):return np.array([[.7,.3]])
    def features(x):
        assert x.shape==(1,2,3000)
        return np.ones((1,52)),np.array([True])
    s=StageContext(Model(),features,'test'); x=np.ones((2,100))
    for t in range(30601,30630): assert s.step(t,x)['end'] is None
    result=s.step(30630,x); assert result['start']==30600 and result['label']=='N2' and result['score']==.7
    assert s.step(30632,x)['end'] is None
