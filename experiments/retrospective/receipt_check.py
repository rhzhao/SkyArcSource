"""Clock-only retrospective. No renderer code, image processing, device calls or trajectory export.
Fixed by the 373 60-request cadence: nominal interval 16.668 ms, one observed phase step 4.167 ms.
The estimator uses only same-segment callbacks seen to start by CPU end of j-1.
Entry precedes publication. The log does not measure the time of consumption.
Data for j and beyond are labels and sampling checks, not inputs. No simulation of changed scheduling.
"""
import os, csv, pathlib, statistics as st, itertools, collections
base = pathlib.Path(os.environ["SKYARC_STUDY_ROOT"])
A = base/'Deliveries/Arc07-Dusk364'
D = base/'Diagnostics/Dusk364'
def rows(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
peaks = {(rec['tag'], int(rec['peak'])) for rec in rows(A/'四拍回调-峰值.csv')
         if rec['pref']=='60' and rec['all_five']=='1' and rec['period'] in ('0','1')}
blocks = [r for r in rows(A/'四拍回调-分母.csv') if r['pref']=='60' and r['period'] in ('0','1')]
cache = {}
def raw(tag):
    if tag not in cache:
        path,=(D/'flights'/('b'+tag[:3])).glob('j'+tag+'-*/data/cadence.csv')
        cache[tag]={int(r['submission']):r for r in rows(path) if r['event']=='submitted'}
    return cache[tag]
def t(r, col):
    return 1000*float(r[col+'_s'])
def at(r):
    return max(t(r,'complete_cb'),t(r,'present_cb'))
# Confirm the ordering of the callbacks in the published 5-submission windows.
def timing():
    for build,period in [('373','1'),('372','1'),('373','0'),('372','0')]:
        events = [(raw(tag), j) for tag,j in peaks if tag[:3]==build and raw(tag)[j]['period']==period]
        print('EVENT', build,period,len(events))
        for k in [-4,-3,-2,-1,0]:
            delta = [at(r[j+k])-t(r[j],'commit') for r,j in events]
            print(k, 'earliest/median/latest vs commit',*[round(x,3) for x in (min(delta),st.median(delta),max(delta))],
                  'GPU, both by CPUend(j-1)',sum(t(r[j+k],'complete_cb')<=t(r[j-1],'cpu_end') for r,j in events),
                  sum(at(r[j+k])<=t(r[j-1],'cpu_end') for r,j in events))
# Prospective clock cut. Use the same prior four records (j-4 to j-1). The source blocks
# delimit the retrospective evaluation population only. Do not require that j+1 be in
# the block to label a long interval. The historic four-beat label also requires j+1.
def test():
    for b in blocks:
        tag=b['tag']
        r=raw(tag)
        for j in range(int(b['left'])+4,int(b['right'])+1):
            x=[r[i] for i in range(j-4,j+1)]
            if not all(14.667<=float(z['flight_tick_ms'])<=18.667 for z in x[:4]):
                continue
            assert all(z['completed']=='1' and z['received']=='1' and z['status']=='4' and t(z,'present')>0 and t(z,'gpu_end')>0 for z in x)
            assert all(int(a['attempt'])+1==int(c['attempt']) for a,c in zip(x,x[1:]))
            cutoff=t(r[j-1],'cpu_end')
            p=t(r[j],'present')-t(r[j-1],'present')
            est=t(r[j-4],'present')+16.668-t(r[j-3],'gpu_end')
            prev=t(r[j-4],'present')-t(r[j-4],'gpu_end')
            both=at(r[j-4])<=cutoff and t(r[j-3],'complete_cb')<=cutoff
            yield (tag[:3],b['period'],tag,b['marker'],j,b['left'],b['right'],p>=27.0,
                   (tag,j) in peaks,est if both else None,prev if at(r[j-4])<=cutoff else None)
def summary(data):
    for build,p in [('373','1'),('372','1'),('373','0'),('372','0')]:
        block=[r for r in data if r[0]==build and r[1]==p]
        print('SAMPLE',build,p,'N',len(block),'long',sum(r[7] for r in block),'four',sum(r[8] for r in block))
        for idx,name in ((9,'gpu'),(10,'both')):
            ok=[r for r in block if r[idx] is not None]
            sel=[r for r in ok if 0<r[idx]<=4.167]
            print(name,'readable',len(ok),'flags',len(sel),'long',sum(r[7] for r in sel),'not_long',sum(not r[7] for r in sel),'four',sum(r[8] for r in sel))
            for label,entries in [('long', [r for r in ok if r[7]]),('nonlong',[r for r in ok if not r[7]])]:
                if entries:
                    print(name, label, 'median',round(st.median(r[idx] for r in entries),3))
        for key,g in itertools.groupby(block, key=lambda r:(r[2],r[3])):
            group=list(g)
            good=[r for r in group if r[9] is not None and 0<r[9]<=4.167]
            if p=='1':print(key,'sample',len(group),'long',sum(r[7] for r in group),'flags',len(good),'true',sum(r[7] for r in good))


def crossings(data):
    # Exploratory event definition, no fit or timing feedback. Keep the previous
    # observation and the entire outcome window in the same original block.
    for build,period in [('373','1'),('372','1'),('373','0'),('372','0')]:
        arm=[r for r in data if r[:2]==(build,period)]
        ix={(r[2],r[3],r[5],r[4]):r for r in arm}
        assert len(arm)==len(ix)
        leads=[]
        for r in arm:
            a=raw(r[2]); j=r[4]
            leads.append(t(a[j-1],'cpu_end') - max(at(a[j-4]), t(a[j-3],'complete_cb')))
        print('CROSS',build,period,'min signal lead before cutoff ms',round(min(leads),3))
        assert min(leads) > 1
        for span in (0,2):
            detail=collections.Counter()
            eligible=0; base=0; flagged=0; right=0; flagged_on_time=0; unique=set(); all_long=set()
            for r in arm:
                seq=[ix.get((r[2],r[3],r[5],r[4]+n)) for n in range(-1,span+1)]
                if None in seq: continue
                eligible+=1
                y=[(q[2],q[4]) for q in seq[1:] if q[7]]
                base+=int(bool(y))
                all_long.update(y)
                if not (seq[0][9]>4.167 and 0<r[9]<=4.167):continue
                flagged+=1
                right+=int(bool(y))
                flagged_on_time+=int(r[7])
                unique.update(y)
                detail[(r[2],r[3],y[0][1]-r[4] if y else -1)]+=1
            if span==2:
                print('distribution (-1 means none within window, offset 0/1/2)',sorted(detail.items()))
            print('horizon',span,'eligible',eligible,'baseline events',base,'alerts',flagged,'with long',right,'at j',flagged_on_time,
                  'unique long reached',len(unique),'unique long in eligible intervals',len(all_long))
def observed_switch():
    for item in rows(A/'终验-调度切换.csv'):
        tag=item['tag']
        if tag[:3] not in ('372','373') or item['kind']!='up':
            continue
        r=raw(tag)
        h=int(item['anchor_sub'])
        if r[h]['period']!='1':
            continue
        # first_match indexes attempts, not successful submissions. They can diverge.
        first=next(j for j in range(h+1,h+10) if j in r and 7<float(r[j]['flight_tick_ms'])<10)
        assert int(r[first]['attempt'])==int(item['first_match'])
        assert int(r[h]['attempt'])==int(item['anchor_attempt'])
        assert r[h]['marker']==r[first]['marker'] and r[h]['segment']==r[first]['segment']
        assert at(r[first])>0 and t(r[first],'present')>0
        assert r[h]['flight_pref_hz']=='60' and r[h+1]['flight_pref_hz']=='120'
        print('ANCHOR',tag,item['marker'],h,'P h-1,h,h+1,h+2',
              *[round(t(r[k],'present')-t(r[k-1],'present'),3) for k in range(h-1,h+3)],
              'h commit and presentation vs CPUend(h)',
              *[round(t(r[h],k)-t(r[h],'cpu_end'),3) for k in ('commit','present')])
        print('OBSERVED',tag, item['marker'], h,first,'ms from anchor CPUend to matching callback, commit, presentation',
              *[round(t(r[first],k)-t(r[h],'cpu_end'),3) for k in ('callback','commit','present')])
if __name__=='__main__':
    timing()
    result=list(test())
    summary(result)
    crossings(result)
    observed_switch()
