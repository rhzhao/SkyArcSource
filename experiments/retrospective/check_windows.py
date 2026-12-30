"""Read only submitted frame records for the nominated historical windows.
No images, device calls, new benchmark, coordinate export or identity fields.
Timestamps are wall time for rates. Source sim_s cuts define trajectory windows.
"""
import collections
from statistics import median, mean
import receipt_check as c
from receipt_check import rows, t
from math import isclose, sqrt, hypot

def read_paths():
    hand = rows(c.D/'A04/tables/replay.csv')
    for sl in ('3','4'):
        source = [x for x in rows(c.D/'before/flight-v2'/('frames-v2-'+sl+'.csv')) if x['event']=='submitted']
        r = {int(x['submission']):x for x in source}
        assert len(r)==len(source)
        for h in hand:
            case=h['case']
            if h['slot']!=sl or case not in ('W1','W2','W3','W5'): continue
            v=[r[i] for i in range(int(h['first']),int(h['last'])+1)]
            assert sl==h['slot'] and len(v)-1==int(h['direct_n'])
            yield '364-'+case, v, float(h['fps'])
            if case in ('W1','W5'):
                a,b={'W1':(77.8,80.8),'W5':(38.9,41.9)}[case]
                assert float(v[0]['sim_s'])<a<b<float(v[-1]['sim_s'])
                yield '364-'+case+'cut', [x for x in v if a<=float(x['sim_s'])<b], None
    for table in ['370住宅-局部说明.csv','369山坡西岸-局部说明.csv']:
        for k in rows(c.A/table):
            if k['original_complete']!='1' or k['window']!='focus3s':continue
            tag=k['build']+'-'+k['tag']
            lo,hi=int(k['first_serial']),int(k['last_serial'])
            a,b=float(k['source_from_s']),float(k['source_until_s'])
            r=c.raw(tag)
            v=[r[i] for i in range(lo,hi+1)]
            assert len(v)==int(k['n'])==int(k['direct_n'])+1
            assert float(r[lo-1]['sim_s'])<a<=float(v[0]['sim_s'])<=float(v[-1]['sim_s'])<b<=float(r[hi+1]['sim_s'])
            yield tag+'-'+k['arm'],v,float(k['fps'])

def validate(v):
    assert len({(x['build'],x['segment'],x['marker'],x['thermal'],x['clock'],x['low_power']) for x in v})==1
    for x in v:
        assert [x[k] for k in 'event live period weather view quality rt t2 status reset dropped w h out_w out_h'.split()]==['submitted','1','1','0','0','1','1','1','4','0','0','1536','1081','2853','2007']
        assert 0<t(x,'gpu_start')<t(x,'gpu_end') and t(x,'present')>0
    for a,b in zip(v,v[1:]):
        assert all(int(b[k])==int(a[k])+1 for k in ('submission','attempt'))
        assert all(t(b,k)>t(a,k) for k in ('present','gpu_end','gpu_start','commit','sim'))

def summarize(tag,v,expected):
    validate(v)
    pairs=list(zip(v,v[1:]))
    n=len(pairs)
    def intervals(col): return [t(b,col)-t(a,col) for a,b in pairs]
    p,g=intervals('present'),intervals('gpu_end')
    fps=1000*n/sum(p)
    if expected is not None: assert abs(fps-expected)<0.00051,(tag,fps,expected)
    # With increasing start/end, uncovered time inside [first GPU end, last GPU end]
    # is the sum of positive gaps. Check with an independently merged union.
    signed=[t(b,'gpu_start')-t(a,'gpu_end') for a,b in pairs]
    holes=sum(max(0,u) for u in signed)
    lo,hi=t(v[0],'gpu_end'),t(v[-1],'gpu_end')
    end=lo
    covered=0
    for l,h in sorted((max(lo,t(x,'gpu_start')), min(hi,t(x,'gpu_end'))) for x in v):
        covered+=max(0,h-max(end,l))
        end=max(h,end)
    assert isclose(holes,hi-lo-covered,abs_tol=.0001)
    hud=collections.Counter(int(z['hud']) for z in v[1:])
    # Pose::mach approximation, not air-relative flight telemetry.
    proxy=[hypot(*(float(x['v'+k]) for k in 'xyz'))/sqrt(1.4*287.05*(288.15-.0065*float(x['y']))) for x in v]
    vals=[tag,v[0]['thermal'],v[0]['clock'],n,1000*n/sum(p),sum(p)/1000,median(p),median(g),median(intervals('commit')),median(intervals('callback')),
          median(t(x,'gpu_end')-t(x,'gpu_start') for x in v[1:]),median(float(x['work_ms']) for x in v[1:]),
          median(float(x['wait_ms']) for x in v[1:]),holes,max(signed),sum(x['queued']=='2' for x in v[1:]),
          sum(n for i,n in hud.items() if i&8),hud[0],sum(n for i,n in hud.items() if i&1),sum(dt>=65 for dt in p),sum(dt>=65 for dt in g),sum(int(z['uploads'])>0 for z in v[1:]),sum(int(z['stream'])>0 for z in v[1:]),min(proxy),max(proxy)]
    print(*[format(x,'.3f') if isinstance(x,float) else x for x in vals])
    return vals

if __name__=='__main__':
    print('label heat clock intervals FPS seconds P50 G50 C50 callback50 span50 work50 wait50 uncoveredSum maxSignedGap queue2_n syncHUD_n noHUD_n asyncResult_n Pge65_n Gge65_n uploaded_n streaming_n proxyMach_low proxyMach_high')
    w={label:summarize(label,v,expected) for label,v,expected in read_paths()}
    assert len(w)==16 and round(w['364-W1cut'][4],2)==14.03
    print('370 dayhomes base equal-trip mean',round(mean(w[k][4] for k in ['370-dH01b-base','370-dH04-base']),3))
