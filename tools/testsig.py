"""A made-up distorted guitar riff (Karplus-Strong strings through a crude amp) to audition and level the IRs."""
import numpy as np
from scipy import signal
SR=48000
def ks(freq, dur, rng, bright=0.5):
    n=int(dur*SR); p=int(SR/freq); buf=rng.uniform(-1,1,p); out=np.zeros(n)
    buf=signal.lfilter([bright,1-bright],[1],buf)
    idx=0
    for i in range(n):
        v=buf[idx]; nxt=buf[(idx+1)%p]; buf[idx]=0.996*0.5*(v+nxt); out[i]=v; idx=(idx+1)%p
    return out
def riff(seed=3):
    rng=np.random.default_rng(seed)
    E2=82.41
    chords=[[0,7,12],[0,7,12],[3,10,15],[5,12,17],[0,7,12],[-2,5,10],[0,7,12],[0,7,12]]
    out=np.zeros(int(SR*4.2)); t=0
    for k,ch in enumerate(chords):
        dur=0.5 if k<7 else 0.7
        seg=sum(ks(E2*2**(s/12),dur,rng,0.6)*(1-0.15*j) for j,s in enumerate(ch))
        s=int(t*SR); out[s:s+len(seg)]+=seg[:len(out)-s]; t+=dur
    x=signal.lfilter(*signal.butter(2,90/(SR/2),"high"),out)
    x=np.tanh(6*x)                       # the amp
    x=signal.lfilter(*signal.butter(1,7000/(SR/2),"low"),x)
    return x/np.abs(x).max()*0.5
if __name__=='__main__':
    import os, ghr_paths; os.makedirs(ghr_paths.WORK, exist_ok=True); np.save(os.path.join(ghr_paths.WORK, 'riff.npy'), riff())
