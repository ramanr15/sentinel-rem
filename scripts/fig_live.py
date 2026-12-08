import json, sys, numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt, datetime as d
t=pd.read_csv('runs/garnet_live1/analysis_live/timeline.csv',index_col=0)
L={r['t']:r for r in map(json.loads,open('runs/garnet_live1/live_log.jsonl'))}
tz=d.timezone(d.timedelta(hours=5.5))
hh=np.array([(lambda c:c.hour+c.minute/60)(d.datetime.fromtimestamp(L[i]['submitted'],tz)) for i in t.index])
plt.rcParams.update({'font.size':8,'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':0.6})
C1,C2,G,K='#2a6fdb','#d9822b','#b0b0b0','#555555'
fig,axs=plt.subplots(2,2,figsize=(7.0,3.9),sharex=True); ax=axs.ravel()
a=ax[0]
others=t[[f'e1_q{q}' for q in range(5)]].mean(axis=1)
a.plot(hh,t.e1_q5,'o-',color=C1,lw=1.2,ms=3,label='QB17 $P(0\\,|\\,1)$')
a.plot(hh,others,'s-',color=K,lw=1.0,ms=2.5,label='other five qubits, mean $P(0\\,|\\,1)$')
a.axhline(0.0452,color=G,lw=1,ls='--'); a.text(13.6,0.050,'QB17, provider-reported',fontsize=6,color='#888888',va='bottom')
a.set_ylabel('readout error'); a.legend(frameon=False,fontsize=6.5,loc='upper right'); a.set_ylim(0,0.17)
a=ax[1]
cs=t.logR_sentinel_certified.replace(-np.inf,np.nan)
a.plot(hh,t.logR_sentinel,'o-',color=C1,lw=1.2,ms=3,label='plug-in (pre-registered)')
a.plot(hh,cs,'s-',color=C2,lw=1.2,ms=3,label='certified')
a.axhline(8.70,color=C1,lw=0.8,ls=':'); a.axhline(6.91,color=C2,lw=0.8,ls=':')
for i,ser,col,mk in [(19,t.logR_sentinel,C1,'o'),(23,cs,C2,'s')]:
    j=list(t.index).index(i); a.plot(hh[j],ser.loc[i],mk,ms=8,mfc='none',mec=col,mew=1.2)
a.set_ylabel('log detector statistic'); a.legend(frameon=False,fontsize=6.5,loc='upper left'); a.set_ylim(-2,13)
a=ax[2]
for c,col,lab in [('err_unmitigated',G,'unmitigated'),('err_static',K,'static'),('err_sentinel',C1,'SENTINEL')]:
    a.plot(hh,t[c],'o-',color=col,lw=1.1,ms=2.5,label=lab)
a.set_ylabel('product-probe error'); a.legend(frameon=False,fontsize=6.5,ncol=3,loc='upper left'); a.set_ylim(0.04,0.105)
a=ax[3]
a.bar(hh,t.turnaround_s/60,width=0.2,color=G)
a.set_yscale('log'); a.set_ylabel('turnaround (min)')
for a_ in ax[2:]: a_.set_xlabel('time of day, 8 December 2026 (IST)')
for k,a_ in enumerate(ax): a_.set_title('abcd'[k],loc='left',fontweight='bold',fontsize=9,pad=3)
fig.tight_layout(h_pad=0.8,w_pad=1.5)
fig.savefig('paper/figs/live1.pdf'); fig.savefig('paper/drafts/live1.png',dpi=160)
