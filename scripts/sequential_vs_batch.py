"""Sequential against batch-by-batch monitoring of one channel (review request): power to catch
a step of one channel's rate within six batches, and false alarms with no change, for the
certified detector, the plug-in SR detector, a per-batch binomial test with Bonferroni over a
fixed horizon, and the same test with anytime alpha spending. C = 24 channels, alpha = 0.024.

    python scripts/sequential_vs_batch.py
"""
import sys, numpy as np
from scipy import stats
sys.path.insert(0,'src')
from sentinel_rem.monitor import ExactChangeDetector, SRDetector
rng=np.random.default_rng(3)
def loc(k,m):
    x=np.zeros((1,2,2)); x[0,1,0]=k; x[0,1,1]=m-k; x[0,0,0]=1; return x
def run(kind,p0,dlt,m,sims,C=24,alpha=0.024,T=12,change=7):
    h=fa=0
    for _ in range(sims):
        if kind=='sr':
            d=SRDetector(n=1,alpha=alpha*1/ (T)) # threshold 2/alpha'; set below
        K,M=rng.binomial(2*m,p0),2*m
        if kind=='exact':
            d=ExactChangeDetector(n=1,alpha_run=alpha,reset_mode='fresh',channels=C); d.seed(loc(K,M))
        if kind=='sr':
            d=SRDetector(n=1,alpha=alpha/ (C/2)*1.0); d.seed(loc(K,M))   # log threshold log(2*1/alpha') = log(C/alpha)
        for t in range(1,T+1):
            p=p0+(dlt if t>=change else 0); k=rng.binomial(m,p)
            if kind in('exact','sr'):
                al=d.update(loc(k,m))['alarm']
            else:
                ph=(K+0.5)/(M+1); pv=min(stats.binom.sf(k-1,m,ph),stats.binom.cdf(k,m,ph))
                thr= alpha/(C*T) if kind=='batch_fixed' else alpha/C/(t*(t+1))
                al=pv<thr; K+=k; M+=m
            if al:
                if t>=change: h+=1
                else: fa+=1
                break
    return h/sims, fa/sims
for kind in ('exact','sr','batch_fixed','batch_anytime'):
    res=[]
    for dlt in (0.02,0.04,0.08):
        for m in (200,400,800):
            res.append((dlt,m,round(run(kind,0.03,dlt,m,500)[0],2)))
    print(kind,res, 'null FA (12 b):',run(kind,0.03,0,200,2000)[1], ' (48 b):', run(kind,0.03,0,200,800,T=48,change=999)[1], flush=True)
