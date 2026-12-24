"""Main-thread only. Synthetic Python replay costs. No engine, GPU or device timing."""
import json
import sys
from statistics import median
from time import perf_counter_ns, process_time_ns
from fixture import LIGHTS, STATES, provenance
from pipeline import frames

def replay(arm,profile=False):
    # One dynamic sample per event. Switch the immutable table at the boundary
    # for the next event. No repeated "stable" renders to inflate credit.
    count = 0
    for i,phase,frame,stats,_,_ in frames(arm=='B',profile=profile,faults=False,live_only=True):
        count += 1
        if profile:
            for (_,l),group in frame.groups.items():
                c = stats[l]
                c['emitted'] += group.emitted
                c['active'] += group.method!='off'
                c['terrain'] += group.terrain
    assert count==len(STATES)
    return stats

def position(arm,n):
    w0,c0 = perf_counter_ns(),process_time_ns()
    for _ in range(n):
        replay(arm)
    cpu = process_time_ns()-c0
    wall = perf_counter_ns()-w0
    return dict(arm=arm,wall_ms=wall/(n*len(STATES)*1e6),cpu_ms=cpu/(n*len(STATES)*1e6))

def main():
    if not __debug__:
        raise RuntimeError('python optimization disabled for this test')
    n = int(sys.argv[1]) if len(sys.argv)>1 else 1
    assert 1<=n<=30
    provenance()
    replay('A')
    replay('B')
    blocks = []
    for order in ('AAAA','ABBA','BAAB','AAAA','BAAB','ABBA'):
        samples = [position(a,n) for a in order]
        x,y,z,w = [p['wall_ms'] for p in samples]
        outside,inside = (x+w)/2,(y+z)/2
        diff = (outside-inside) * (-1 if order=='BAAB' else 1)
        drift = abs(x-w)/outside
        blocks.append(dict(order=order,samples=samples,drift=drift,
                           drift_under_10pct=drift<.10,difference_ms=diff))
    active = [b for b in blocks if b['order']!='AAAA' and b['drift_under_10pct']]
    aa = [abs(b['difference_ms']) for b in blocks if b['order']=='AAAA']
    # This instrumented cost breakdown is separate from the uninstrumented blocks.
    full = replay('A',True)
    cache = replay('B',True)
    for l in LIGHTS:
        assert cache[l]['terrain']==full[l]['terrain']
    print(json.dumps(dict(scope='CPU synthetic, ms per event. A full, B incremental. Positive difference favors B. No thermal telemetry or engine timing.',
                          python=sys.version,events=len(STATES),replays_per_position=n,
                          blocks=blocks,aa_max_abs_ms=max(aa),under_drift=len(active),
                          both_orders=len(set(b['order'] for b in active))==2,
                          median_difference_ms=median(b['difference_ms'] for b in active) if active else None,
                          profiled_one_replay={'full':full,'cache':cache}),indent=2))
if __name__=='__main__':
    main()
