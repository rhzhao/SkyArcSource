"""What the last phone round can and cannot bound for W0. No triangle share is ever turned into time."""
import csv,json,statistics as st
from bisect import bisect_left
from collections import defaultdict
D='../../../';rd=lambda p:list(csv.DictReader(open(p)))
plan={(r['run'],int(r['row'])):r for r in rd('device_plan.csv')}
P=defaultdict(dict)
for r in rd(D+'analysis/metal/swept2/parts.csv'):
    if r['stage']in('Survey and flight','Planar reflection'):P[int(r['serial'])][r['stage'][0],r['channel'][0]]=(int(r['logged_ns'])/1e6,int(r['single_ns'])/1e6,int(r['unmapped_overlap_ns']))
C={int(r['serial']):r for r in rd(D+'analysis/metal/swept2/frames.csv')if r['eligible']=='True'}
draw={}
for r in rd('../r2/frames.csv'):draw[int(r['serial'])]=(float(r['t']),int(r['skip_draws']),int(r['skip_tris']))
tt=sorted((float(r['t']),s)for s,r in C.items());ts=[x[0]for x in tt];rows=[]
for n,(t,k,tr)in sorted(draw.items()):
    i=min((j for j in(bisect_left(ts,t)-1,bisect_left(ts,t))if 0<=j<len(ts)),key=lambda j:abs(ts[j]-t));u,sn=tt[i];v=P[sn]['S','V'];q=plan.get(('10-trace',sn))
    rows.append(dict(serial=n,t=t,w0_draws=k,w0_tris=tr,trace_row=sn,trace_t=u,dt_ms=round(1000*(u-t),2),trace_w0_draws=q['w0_draws']if q else'',gpu_span_ms=float(C[sn]['gpu_ms']),main_vertex_ms=round(v[0],6),main_vertex_only_active_ms=round(v[1],6),unknown_overlap_ns=v[2],conditional_ceiling_ms=round(v[0],6)if k else 0.,frozen_timeline_ceiling_ms=round(v[1],6)if k else 0.))
with open('signal123.csv','w')as f:
    w=csv.DictWriter(f,rows[0]);w.writeheader();w.writerows(rows)
S=lambda r:r['serial'];sets={'town289_348':range(289,349),'east520_579':range(520,580),'point211_490_610':(211,490,610),'all123':range(1,691)};out=[]
for n,g in sets.items():
    a=[r for r in rows if S(r)in g];b=[r for r in a if r['w0_draws']];x=lambda k,z=b:[r[k]for r in z]
    d=dict(set=n,frames=len(a),frames_with_w0=len(b),identical_command_frames=len(a)-len(b),distinct_trace_rows=len({r['trace_row']for r in a}),max_abs_dt_ms=max(abs(r['dt_ms'])for r in a),assumption_free_lower='none',assumption_free_upper='frame span only')
    for k in('gpu_span_ms','main_vertex_ms','main_vertex_only_active_ms'):y=x(k);d[k+'_min_med_max']='/'.join(f'{q:.3f}'for q in(min(y),st.median(y),max(y)))
    d['set_mean_conditional_ceiling_ms']=round(st.mean(x('conditional_ceiling_ms',a)),3);d['set_mean_frozen_timeline_ceiling_ms']=round(st.mean(x('frozen_timeline_ceiling_ms',a)),3);d['set_median_conditional_ceiling_ms']=round(st.median(x('conditional_ceiling_ms',a)),3)
    out.append(d)
with open('signal_summary.csv','w')as f:
    w=csv.DictWriter(f,out[0]);w.writeheader();w.writerows(out)
for d in out:print(json.dumps(d))
print('nominal and trace-row W0 presence disagree',[(r['serial'],r['w0_draws'],r['trace_w0_draws'])for r in rows if (r['w0_draws']>0)!=(int(r['trace_w0_draws']or 0)>0)],'rows with unlabelled overlap',sum(r['unknown_overlap_ns']>0 for r in rows))
print('main vertex exceeds frame span',sum(r['main_vertex_ms']>r['gpu_span_ms']for r in rows))
# Recorded rows inside the two spans, evaluated at their own pose.
SP={'town':(7.6,9.6),'town_zero_upload':(7.6,8.6),'east':(15.3,17.3)};run={}
for r in('02-f','09-f','10-trace','04-half-blocks'):
    f=rd(D+f'runs/{r}/data/flight.csv');n=rd(D+f'runs/{r}/data/nora.csv');run[r]=(f,n)
    for w,(a,b)in SP.items():
        i=[k for k,x in enumerate(f)if a<=float(x['t'])<b];g=[int(plan[r,k+1]['w0_draws'])>0 for k in i]
        up=(sum(int(n[k]['uploads'])for k in i),sum(int(n[k]['charged_bytes'])for k in i))
        e=''
        if r=='10-trace':
            z=[k+1 for k,h in zip(i,g)if h and k+1 in C];e=f"main vertex on affected rows min/med/max {min(P[k]['S','V'][0]for k in z):.3f}/{st.median(P[k]['S','V'][0]for k in z):.3f}/{max(P[k]['S','V'][0]for k in z):.3f}, alone {st.median(P[k]['S','V'][1]for k in z):.3f}"if z else'no affected row'
        print(r,w,'rows',len(i),'rows with a W0 draw',sum(g),'W0 rows t',[f[k]['t']for k,h in zip(i,g)if h][:3]if w=='east'else'','uploads',up,'heat',{f[k]['thermal']for k in i},e)
ms=lambda x:(float(x['gpu_end_s'])-float(x['gpu_start_s']))*1000
def bins(r,a,b):
    d=defaultdict(list)
    for x in run[r][0]:
        t=float(x['t'])
        if a<=t<b:d[int((t-a)/.1+1e-6)].append(ms(x))
    return {k:st.median(v)for k,v in d.items()}
for w,(a,b)in SP.items():
    x,y=bins('02-f',a,b),bins('09-f',a,b);d=[x[k]-y[k]for k in sorted(x.keys()&y.keys())];print('F02-F09 paired 100 ms bins',w,len(d),'median',round(st.median(d),3),'largest absolute bin',round(max(map(abs,d)),3),'signs',sum(q>0 for q in d),sum(q<0 for q in d))
