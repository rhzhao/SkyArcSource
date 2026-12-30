"""Check the j+2 association without assuming two Metal commands use the GPU concurrently.
Negative signed overlap is an uncovered interval. The loss in *positive* overlap
is a diagnostic proxy only, not recoverable frame time. Dwell durations count direct
intervals inside published blocks. No extrapolation across their boundaries.
"""
import receipt_check as c
from receipt_check import t
import check_windows as w
from statistics import median as med

def blocks():
    for b in c.blocks:
        if b['tag'].startswith('373') and b['period']=='1':
            a,l=int(b['left']),int(b['right'])
            r=c.raw(b['tag'])
            v=[r[i] for i in range(a,l+1)]
            w.validate(v)
            assert all(x['flight_pref_hz']=='60' and x['flight_changes']==b['changes'] for x in v)
            jj=[j for tag,j in sorted(c.peaks) if tag==b['tag'] and a<=j<=l]
            assert all(a+4<=j and j+2<=l for j in jj)
            assert len(jj)==int(b['matching_hit'])
            yield b['tag'],r,a,l,jj

def overlap(r,j):return t(r[j-1],'gpu_end')-t(r[j],'gpu_start')
def gap(r,j):return max(0,-overlap(r,j))
def pos(r,j):return max(0,overlap(r,j))
def dt(r,j,col):return t(r[j],col)-t(r[j-1],col)
def delta(r,j,offsets=(-3,-2,-1)):
    return med(pos(r,j+k) for k in offsets)-pos(r,j+2)
def stats():
    total=totalp=totalgap=0
    pairs=[];control=[];frames=0;served=[]
    for tag,r,a,b,jj in blocks():
        total+=t(r[b],'gpu_end')-t(r[a],'gpu_end')
        totalp+=t(r[b],'present')-t(r[a],'present')
        totalgap+=sum(gap(r,j) for j in range(a+1,b+1))
        frames+=b-a
        pairs.extend((r,j) for j in jj)
        for j in range(a+4,b-1):
            if all(abs(j-h)>5 for h in jj):
                control.append((r,j))
        if jj:
            served.extend((r,j) for j in range(a+1,b+1))
            print('block',tag,a,b,'events',len(jj),'sum delta',round(sum(delta(r,j) for j in jj),3),
                  'sum gap j+2',round(sum(gap(r,j+2) for j in jj),3))
    assert len(pairs)==37
    print('all interior intervals',frames,'G sum',round(total,3),'P sum',round(totalp,3),'positive gaps',round(totalgap,3))
    print('offset n med_P med_G med_C med_overlap no_overlap_n gap_sum instantaneous_command_span_med')
    for off in range(-3,3):
        f=[(r,j+off) for r,j in pairs]
        print(off,len(f),*[round(med(dt(r,j,k) for r,j in f),3) for k in ['present','gpu_end','commit']],
              round(med(overlap(r,j) for r,j in f),3),sum(gap(r,j)>0 for r,j in f),round(sum(gap(r,j) for r,j in f),3),
              round(med(t(r[j],'gpu_end')-t(r[j],'gpu_start') for r,j in f),3))
    print('control eligible (overlap windows can intersect)',len(control),'median and mean delta',round(med(delta(r,j) for r,j in control),3),
          round(sum(delta(r,j) for r,j in control)/len(control),3))
    for offsets in [(-3,-2,-1),(-3,-2),(-1,),(0,),(1,)]:
        d=[delta(r,j,offsets) for r,j in pairs]
        print('offsets',offsets,'median delta',round(med(d),3),'sum',round(sum(d),3),'pct all G',round(100*sum(d)/total,4),
              'pct G for blocks with events',round(100*sum(d)/sum(dt(r,j,'gpu_end') for r,j in served),4))
if __name__=='__main__':stats()
