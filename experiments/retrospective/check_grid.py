"""Offline comparisons only. Predicted grid switches are not instrumented rebuilds.
Source: strictly accepted dayhomes/homes/ridge/west focus windows and the 373 dwell blocks.
Neither repeated frame positions nor nearby samples are taken to be independent.
"""
import collections
from statistics import median as med, mean
import check_windows as w
import snap_guard as s
import receipt_check as c
from receipt_check import t
from check_mac_foliage import label, residual

def cell(x):
    p=[float(x[k])+float(x['eye_'+k]) for k in 'xyz']
    q=[s.dot(a,p)/120 for a in s.axes]
    return tuple(round(y) for y in q),min((.5-abs(y-round(y)))*120 for y in q)

def windows():
    for tag,v,_ in w.read_paths():
        if tag.startswith('364'):continue
        yield tag,tag[:3]+'-'+('homes' if tag.startswith('370') else 'west' if 'mW' in tag else 'ridge')+'-'+tag.split('-')[-1],v
    for b in c.rows(c.A/'四拍回调-分母.csv'):
        if b['tag'][:3]!='373' or b['period']!='1':continue
        source=c.raw(b['tag'])
        v=[source[i] for i in range(int(b['left']),int(b['right'])+1)]
        assert all(x['flight_pref_hz']==b['pref'] and x['flight_changes']==b['changes'] for x in v)
        yield b['tag']+'-'+b['left'],'373-'+b['pref'],v

def estimates(v,eps):
    w.validate(v)
    assert all(x['clear_pair']=='1' for x in v)
    z=[cell(x) for x in v]
    f=[None]+[a[0]!=b[0] for a,b in zip(z,z[1:])]
    def dif(k):return [None]+[t(b,k)-t(a,k) for a,b in zip(v,v[1:])]
    g=dif('gpu_end')
    p=dif('present')
    busy=[None]+[t(b,'gpu_end')-max(t(b,'gpu_start'),t(a,'gpu_end')) for a,b in zip(v,v[1:])]
    span=[t(x,'gpu_end')-t(x,'gpu_start') for x in v]
    good=[i for i in range(2,len(v)-1) if not f[i-1] and not f[i+1] and min(q[1] for q in z[i-2:i+2])>=eps]
    return sum(f[1:]),sum(y[1]<eps for y in z),[(f[i],*[residual(arr,i) for arr in (g,p,busy,span)],g[i],p[i]) for i in good]

def report(eps):
    print('guard_m',eps,'tag totalTransitions near_boundary isolated controls G_resid G_resid_control P_resid busy_resid span_resid G_actual')
    groups=collections.defaultdict(list)
    def fmt(v):
        yes=[q for q in v if q[0]];no=[q for q in v if not q[0]]
        return [len(yes),len(no),label([x[1] for x in yes]),label([x[1] for x in no]),*[label([q[i] for q in yes]) for i in [2,3,4,5]]]
    for tag,group,v in windows():
        n,near,events=estimates(v,eps)
        if eps==.02:print(tag,n,near,*fmt(events))
        groups[group].extend(events)
    for group,events in groups.items():
        print('GROUP',group,*fmt(events))
if __name__=='__main__':
    for eps in (.02,0.,.10):report(eps)
