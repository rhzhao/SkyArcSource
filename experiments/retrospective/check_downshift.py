"""One real low-pressure exit, not a simulation of any changed policy.
The 24 overlapping intervals end at the source receipt, NOT CPU decision wall time.
Check only the observed trace up to the decision. The next receipt is descriptive.
"""
from receipt_check import A,rows,raw,t,at,peaks
from check_windows import validate
from statistics import mean
from collections import Counter
def record():
    cuts=[x for x in rows(A/'终验-调度切换.csv') if x['kind']=='down']
    print('all downshifts in final summary',[(x['tag'],x['marker'],x['anchor_sub'],x['reason']) for x in cuts])
    chosen,=[x for x in cuts if x['tag']=='373-n373L' and x['reason']=='2']
    h=int(chosen['anchor_sub'])
    ref=[x for x in rows(A/'调度复算-切换.csv') if x['tag']=='n373L' and x['anchor']==str(h)]
    assert len(ref)==5 and all((x['prev_request'],x['request'],x['reason'],x['reason_model'],x['model_last_consumed'])==('120','60','2','2','1440') for x in ref)
    x,=[x for x in ref if x['trial']=='cpu0']
    print('trials',[(i['trial'],i['model_last_consumed']) for i in ref])
    j=int(x['model_last_consumed'])
    print('source, anchor, used, remaining',j,h,x['model_used_s'],round(24-float(x['model_used_s']),6))
    v=raw('373-n373L')
    ix=[i for i in range(1,h+1) if v[i]['flight_pref_hz']=='120' and 7.<float(v[i]['flight_tick_ms'])<10.]
    assert ix==list(range(489,h+1)) and v[h+1]['flight_pref_hz']=='60' and v[h+1]['flight_reason']=='2'
    validate([v[i] for i in ix])
    def obs(i,k): return t(v[i],k)-t(v[i-1],k)
    def band(i):
        pairs=[[obs(m,k) for m in range(i-23,i+1)] for k in ('present','gpu_end')]
        assert all(0<y<100 for p in pairs for y in p)
        p,g=[mean(min(42,y) for y in a) for a in pairs]
        return p,g,p<=17.25 and g<=17.45
    start=ix[0]+24
    qualified=[i for i in range(start,j+1) if band(i)[2]]
    assert qualified==[j]
    print('24 intervals ending in',start,'..',j,'eligible light exits',qualified)
    print('end p24 g24 qualifies short_n_6 later_callback_entry_ms_vs_anchor present_counts')
    for m in range(j-1,j+2):
        p,g,ok=band(m)
        print(m,round(p,5),round(g,5),int(ok),sum(obs(i,'present')<14.5 for i in range(m-5,m+1)),round(at(v[m])-t(v[h],'cpu_end'),4),
              dict(Counter(round(obs(i,'present'),3) for i in range(m-23,m+1))))
    tail=[i for i in range(h+1,len(v)+1) if v[i]['flight_pref_hz']=='60']
    assert tail==list(range(1444,1678))
    validate([v[i] for i in tail])
    later=[i for i in tail if ('373-n373L',i) in peaks]
    print('next 60 block since h+1 through',tail[-1],'four beats',len(later),'sim_s endpoints',round(float(v[later[0]]['sim_s']),4),round(float(v[later[-1]]['sim_s']),4))
    print('The controller stops on the first decisive receipt. The next receipt may not have been published at that point.')
if __name__=='__main__':record()
