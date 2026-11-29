from collections import deque
import numpy as np
from scipy.signal import butter,sosfilt,sosfilt_zi,welch
from scipy.integrate import trapezoid

BANDS = {"delta":(.5,4),"theta":(4,8),"alpha":(8,12),"sigma":(11,16),"beta":(13,30),"gamma":(30,40)}
CUES = {"delta":"delta","sigma":"sigma","disturbance":"calming","rem-like disturbance":"calming"}

def spectrum(x,fs,segment):
    n = round(segment*fs)
    f,p = welch(x,fs=fs,window="hann",nperseg=n,noverlap=n//2)
    def power(lo,hi):
        grid=np.r_[lo,f[(f>lo)&(f<hi)],hi]
        return float(trapezoid(np.interp(grid,f,p),grid))
    total=power(.5,40)
    if total<=1e-12 or not np.isfinite(total):
        raise ValueError("zero or invalid spectrum")
    absolute={b:power(*edges) for b,edges in BANDS.items()}
    return absolute,{b:v/total for b,v in absolute.items()},f.tolist(),p.tolist()

class Channel:
    def __init__(self,c,fs):
        self.c,self.fs=c,fs
        self.sos=butter(4,[.5,40],fs=fs,btype="bandpass",output="sos")
        self.zi=None
        self.history=deque(maxlen=c["history"])
        self.reset_signal()
    def reset_signal(self):
        self.raw=deque(maxlen=self.c["window"])
        self.filtered=deque(maxlen=self.c["window"])
        self.zi=None
        self.age=0
        self.streak=0
        self.context=0
    def update(self,x,eog,emg,emg_base):
        c=self.c
        out={"state":"unavailable","quality":"ok","baseline_count":len(self.history)}
        if not np.all(np.isfinite(x)):
            self.reset_signal()
            return dict(out,quality="invalid samples")
        if self.zi is None: self.zi=sosfilt_zi(self.sos)*x[0]
        y,self.zi=sosfilt(self.sos,x,zi=self.zi)
        self.raw.append(x)
        self.filtered.append(y)
        self.age+=1
        if len(self.raw)<c["window"]:
            return dict(out,quality="buffering")
        raw=np.concatenate(self.raw)
        filtered=np.concatenate(self.filtered)
        out.update(raw=raw.tolist(),filtered=filtered.tolist())
        flags=[]
        if self.age<c["window"]+c["warmup"]: flags.append("filter warmup")
        if c["screen"]:
            if np.max(abs(raw))>c["amplitude_uv"]: flags.append("amplitude")
            if np.std(raw)<c["flat_uv"]: flags.append("flatline")
            if np.max(abs(np.diff(raw)))>c["jump_uv"]: flags.append("discontinuity")
            if eog is not None and (not np.isfinite(eog).all() or max(abs(eog))>c["eog_uv"]): flags.append("EOG")
            if emg is not None and (not np.isfinite(emg) or (emg_base and emg>c["emg_ratio"]*emg_base)): flags.append("EMG")
        if flags:
            self.streak=self.context=0
            return dict(out,quality=", ".join(flags))
        try: ab,r,f,p=spectrum(filtered,self.fs,c["segment"])
        except ValueError:
            self.streak=self.context=0
            return dict(out,quality="invalid spectrum")
        out.update(absolute=ab,relative=r,f=f,psd=p)
        v=np.array(list(r.values()))
        if len(self.history)<c["calibration"]:
            self.history.append(v)
            return dict(out,state="calibrating")
        base=np.maximum(np.median(self.history,axis=0),.001)
        dt,st=(float(np.clip(c["delta_factor"]*base[0],.40,.70)),float(np.clip(c["sigma_factor"]*base[3],.12,.40))) if c["adaptive"] else (.55,.20)
        changes=np.array([1-v[0]/base[0],v[4]/base[4]-1,v[5]/base[5]-1])
        ratios=changes/[c["delta_drop"],c["beta_rise"],c["gamma_rise"]]
        score=float(np.dot(np.clip(ratios,0,1),c["weights"]))
        # Past delta/sigma evidence persists briefly across a transition.
        prior_context=self.context>0
        rem=(eog is not None and emg_base is not None and emg is not None and
             np.std(eog)>10 and emg<=emg_base and v[0]<.30 and v[1]>v[2])
        ordinary=prior_context and bool(np.all(ratios>=1))
        alternate=prior_context and rem and bool(np.all(ratios[1:]>=1))
        candidate=ordinary or alternate
        self.streak=self.streak+1 if candidate else 0
        delta,sigma=v[0]>=dt,v[3]>=st
        self.context=15 if (delta or sigma) and not candidate else max(0,self.context-1)
        if candidate:
            state=("rem-like disturbance" if alternate else "disturbance") if self.streak>=c["persistence"] else "transition"
        elif delta and sigma: state="conflict"
        elif delta: state="delta"
        elif sigma: state="sigma"
        else: state="stable"
        if not candidate: self.history.append(v)
        return dict(out,state=state,score=score,delta_threshold=dt,sigma_threshold=st,
                    changes=changes.tolist(),context="REM-like proxy" if rem else ("recent sleep-like EEG" if prior_context else "uncertain"))

class Engine:
    def __init__(self,c,fs=100):
        self.c=c
        self.ch=[Channel(c,fs),Channel(c,fs)]
        self.eyes=deque(maxlen=c["window"])
        self.muscle=deque(maxlen=c["window"])
        self.emg_history=deque(maxlen=c["history"])
        self.next_cue=0
    def update(self,t,x,eog=None,emg=None):
        if eog is not None: self.eyes.append(eog)
        if emg is not None: self.muscle.append(emg)
        eye=np.concatenate(self.eyes) if self.eyes else None
        muscle=max(self.muscle) if self.muscle else None
        base=float(np.median(self.emg_history)) if len(self.emg_history)>=self.c["calibration"] else None
        ch=[channel.update(a,eye,muscle,base) for channel,a in zip(self.ch,x)]
        states=[z["state"] for z in ch]
        possibilities={CUES[s] for s in states if s in CUES}
        agree=len(possibilities)==1 and all(s in CUES for s in states)
        proposal=next(iter(possibilities)) if len(possibilities)==1 else None
        good=all(z["quality"]=="ok" for z in ch)
        if emg is not None and np.isfinite(emg) and good and not any(s in ("disturbance","rem-like disturbance","transition") for s in states):
            self.emg_history.append(emg)
        reason="no trigger"
        if not good: reason="quality"
        elif "calibrating" in states: reason="calibrating"
        elif "conflict" in states or "transition" in states or len(possibilities)>1: reason="uncertain"
        elif proposal and self.c["strict"] and not agree: reason="channel disagreement"
        elif proposal and t<self.next_cue: reason="cooldown"
        elif proposal:
            reason="eligible"
            self.next_cue=t+self.c["cooldown"]
        return dict(time=t,channels=ch,agreement=agree,proposal=proposal,reason=reason,
                    cue=proposal if reason=="eligible" else None,cooldown=max(0,self.next_cue-t))
