"""Causal sample-level candidate detection; research replay, not clinical scoring."""
from collections import deque
from dataclasses import dataclass, asdict
import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi, lfilter

CHANNELS = ('EEG Fpz-Cz', 'EEG Pz-Oz')

@dataclass(frozen=True)
class Params:
    fs: int = 100
    warmup: int = 2
    calibration: int = 20
    history: int = 60
    sigma_floor_uv: float = 4.0
    sigma_factor: float = 1.6
    sigma_mad: float = 3.0
    spindle_min_s: float = .5
    spindle_max_s: float = 2.0
    slow_min_s: float = .8
    slow_max_s: float = 2.0
    slow_negative_uv: float = 15.0
    slow_peak_to_peak_uv: float = 40.0
    amplitude_uv: float = 200.0
    flat_uv: float = .5
    jump_uv: float = 100.0

class MicroChannel:
    def __init__(self, name, params=Params()):
        self.name, self.p = name, params
        fs = params.fs
        self.sigma = butter(3, [11, 16], fs=fs, btype='bandpass', output='sos')
        self.slow = butter(2, [.5, 1.25], fs=fs, btype='bandpass', output='sos')
        self.env_b = np.ones(round(.2*fs))/round(.2*fs)
        self.baseline = deque(maxlen=params.history)
        self.last_end = None
        self.reset_signal()

    def reset_signal(self):
        self.szi = self.wzi = None
        self.ezi = np.zeros(len(self.env_b)-1)
        self.age = 0
        self.previous_raw = self.previous_slow = None
        self.spindle = self.cycle = None

    def threshold(self):
        if len(self.baseline) < self.p.calibration:
            return None
        a = np.asarray(self.baseline)
        med = float(np.median(a))
        mad = float(np.median(np.abs(a-med)))
        return max(self.p.sigma_floor_uv, self.p.sigma_factor*med, med+self.p.sigma_mad*1.4826*mad)

    def update(self, end, chunk):
        p = self.p; fs = p.fs
        x = np.asarray(chunk, dtype=float)
        if x.shape != (fs,):
            raise ValueError(f'Expected one second ({fs} samples)')
        if self.last_end is not None and end != self.last_end+1:
            self.reset_signal(); self.baseline.clear()
        self.last_end = end
        reason = 'ok'
        if not np.isfinite(x).all(): reason = 'invalid samples'
        elif np.max(np.abs(x)) > p.amplitude_uv: reason = 'amplitude'
        elif np.std(x) < p.flat_uv: reason = 'flatline'
        elif np.max(np.abs(np.diff(x))) > p.jump_uv or (self.previous_raw is not None and abs(x[0]-self.previous_raw)>p.jump_uv): reason = 'discontinuity'
        if reason != 'ok':
            self.reset_signal()
            return dict(channel=self.name, quality=reason, status='excluded', threshold_uv=self.threshold(), events=[])
        self.previous_raw = float(x[-1])
        if self.szi is None:
            self.szi = sosfilt_zi(self.sigma)*x[0]
            self.wzi = sosfilt_zi(self.slow)*x[0]
        sig, self.szi = sosfilt(self.sigma, x, zi=self.szi)
        slow, self.wzi = sosfilt(self.slow, x, zi=self.wzi)
        squared, self.ezi = lfilter(self.env_b, [1.], sig**2, zi=self.ezi)
        rms = np.sqrt(np.maximum(squared, 0))
        self.age += 1
        th = self.threshold()
        out = dict(channel=self.name, quality='ok', status='ready', threshold_uv=th,
                   baseline_count=len(self.baseline), events=[])
        if self.age <= p.warmup:
            out['status']='warming up'; return out
        if th is None:
            self.baseline.append(float(np.median(rms)))
            out['status']='calibrating'; out['baseline_count']=len(self.baseline)
            return out
        events = out['events']
        had_spindle = self.spindle is not None
        for i, (a, e, w) in enumerate(zip(sig, rms, slow)):
            t = end-1+i/fs
            a,e,w = float(a),float(e),float(w)
            if self.spindle is None:
                if e >= th:
                    self.spindle = dict(start=t, threshold=th, peak=e, crossings=0, last=a)
                    had_spindle=True
            else:
                s=self.spindle
                if e < .65*s['threshold']:
                    dur=t-s['start']
                    hz=s['crossings']/(2*dur) if dur else 0.
                    if p.spindle_min_s<=dur<=p.spindle_max_s and 10<=hz<=17:
                        events.append(dict(kind='spindle_candidate',channel=self.name,start=s['start'],end=t,
                            duration_s=dur,available_at=end,estimated_hz=hz,peak_rms_uv=s['peak'],threshold_uv=s['threshold']))
                    self.spindle=None
                else:
                    s['peak']=max(s['peak'],e)
                    if (s['last']<0<=a) or (s['last']>=0>a): s['crossings']+=1
                    s['last']=a
            # A complete negative then positive filtered cycle, bounded by downward crossings.
            if self.previous_slow is not None and self.previous_slow>=0>w:
                if self.cycle is not None:
                    c=self.cycle; dur=t-c['start']; pp=c['max']-c['min']
                    if p.slow_min_s<=dur<=p.slow_max_s and c['min']<=-p.slow_negative_uv and pp>=p.slow_peak_to_peak_uv and c['max']>0:
                        events.append(dict(kind='slow_wave_candidate',channel=self.name,start=c['start'],end=t,
                            duration_s=dur,available_at=end,estimated_hz=1/dur,negative_peak_uv=c['min'],peak_to_peak_uv=pp))
                self.cycle=dict(start=t,min=w,max=w)
            elif self.cycle is not None:
                self.cycle['min']=min(self.cycle['min'],w); self.cycle['max']=max(self.cycle['max'],w)
                if t-self.cycle['start']>p.slow_max_s: self.cycle=None
            self.previous_slow=w
        if not had_spindle:
            self.baseline.append(float(np.median(rms)))
        return out

class MicroDetector:
    def __init__(self, params=Params()):
        self.channels=[MicroChannel(n, params) for n in CHANNELS]
    def update(self, end, x):
        x=np.asarray(x)
        if x.shape!=(2,self.channels[0].p.fs): raise ValueError('Expected 2 x 100 EEG chunk')
        rows=[c.update(end,y) for c,y in zip(self.channels,x)]
        return dict(time=end, channels=rows, events=[e for c in rows for e in c['events']])
