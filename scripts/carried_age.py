"""Gain of the pooled controller over a carried calibration, by the age of that calibration (post hoc).

Every recorded session with at least three batches before its induced change is paired with the last
session on the same qubits under EVERY earlier provider calibration set, not only the previous one.
`back` = how many recorded sets lie between them (0 = the previous set). Motivates docs/PLAN_NATURAL.md.

    python scripts/carried_age.py
Output: results/review/carried_age.csv
"""
import sys,json,numpy as np,pandas as pd
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
import review_replays as rr
from sentinel_rem.acquisition import load_records
from sentinel_rem.evaluate import evaluate_session
from pathlib import Path
rows=[]; S=[]
for run in sorted((ROOT/'runs').iterdir()):
    if '_na_' in run.name or not (run/'injection_sealed.json').exists() or not (run/'records.jsonl').exists(): continue
    d=json.loads((run/'design.json').read_text()); f=json.loads((run/'records.jsonl').open().readline())
    if f.get('t')!=0 or 'sent:0' not in f['counts']: continue
    c=[x for x in json.loads((run/'calibration_ids.json').read_text()).values() if x] if (run/'calibration_ids.json').exists() else []
    S.append(dict(run=run.name,device=run.name.split('_')[0],layout=str(d['layout']),sent=str(d['sentinels']),time=f.get('time_start'),cal=c[0][:8] if c else '',tau=rr.tau_of(run.name)))
S=pd.DataFrame(S).dropna(subset=['time']); S['time']=S.time.map(lambda t: pd.to_datetime(t,unit='s') if isinstance(t,(int,float)) else pd.to_datetime(t).tz_localize(None)); S=S.sort_values('time')
for b in S.itertuples():
    P=S[(S.device==b.device)&(S.layout==b.layout)&(S.sent==b.sent)&(S.time<b.time)&(S.cal!=b.cal)]
    if b.tau is None or b.tau<4 or P.empty: continue
    P=P.drop_duplicates('cal',keep='last'); dB,rB=load_records((ROOT/'runs')/b.run); dB=dict(dB,twirl=[]); pre=[x for x in rB[1:] if x['t']<b.tau]
    df,_=evaluate_session(dB,[rB[0]]+pre,cfg=rr.cfg('static',rr.POOL),R=2,seed=0); mf=rr.metrics(df,1)['static']
    for i,a in enumerate(P.iloc[::-1].itertuples()):
        _,rA=load_records((ROOT/'runs')/a.run)
        df,_=evaluate_session(dB,[rA[0]]+pre,cfg=rr.cfg('static','sentinel_noreset',rr.POOL),R=2,seed=0); m=rr.metrics(df,1)
        rows.append(dict(B=b.run,A=a.run,cal=b.device[:1]+b.cal,back=i,days=(b.time-a.time).total_seconds()/86400,nb=len(pre),**{f'{k}_{q}':v for q in('batch','session_avg') for k,v in(('carried',m['static'][q]),('ctrl',m[rr.POOL][q]),('bank',m['sentinel_noreset'][q]),('fresh',mf[q]))}))
d=pd.DataFrame(rows); d.to_csv(ROOT/'results/review/carried_age.csv',index=False)
for q in('batch','session_avg'):
    d['g']=d[f'carried_{q}']-d[f'ctrl_{q}']; r=d[d.back==0]; g=r.groupby('cal').g.mean(); print(q,'gain by set',g.round(4).tolist(),'mean',g.mean().round(4),'d',(g.mean()/g.std()).round(2),'w/o max',(g.drop(g.idxmax()).mean()/g.drop(g.idxmax()).std()).round(2),'wins',(g>0).sum(),len(g))
    print(' by how many sets back',d.groupby('back').g.agg(['mean','median','size']).round(4).T.to_string()); d['db']=pd.cut(d.days,[0,1,2,4,8,30]); print(d.groupby('db',observed=True).g.agg(['mean','median','size']).round(4).T.to_string())
