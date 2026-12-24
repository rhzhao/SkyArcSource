"""Read validated per-pair results. Positive = faster. Display intervals determine promotion.
This is a numerical screen only: diagnostic omissions, image/temporal regressions,
and changes without matched final-flight data cannot pass by this script alone.
"""
from collections import defaultdict
import csv, math, statistics as st, sys, re
from pathlib import Path
from measure import write, require

OMISSIONS = set("EJLMOQ")
SERIES = ('series','mode','window','id','heat')

def screen(table):
    groups = defaultdict(list)
    steps = set()
    for r in table:
        key=r['batch'],r['first_step']
        require(key not in steps, f'duplicate pair {key}')
        steps.add(key)
        groups[tuple(r[k] for k in SERIES)+(r['arm'],)].append(r)
    for (*key,arm),rows in sorted(groups.items()):
        if arm == 'A':
            continue
        stage = key[1]=='stages'
        primary='gpu_ms' if stage else 'interval_ms'
        def used(data):
            for r in data:
                if r['usable']=='1' and r['heat'] in ('0','1','2'):
                    for k in ['A_'+primary,'X_'+primary,'gain_'+primary]:
                        require(math.isfinite(float(r[k])), 'invalid frame time')
                    require(min(float(r[t+'_'+primary]) for t in 'AX')>0, 'non-positive duration')
                    delta=float(r['A_'+primary])-float(r['X_'+primary])
                    require(abs(delta-float(r['gain_'+primary])) < 1e-6, 'wrong gain sign')
                    yield r
        base=list(used(groups.get((*key,'A'),[])))
        test=list(used(rows))
        result=dict(zip(SERIES,key))
        rev=sum(int(r['reverse']) for r in test)
        result.update(arm=arm, metric=primary, n=len(test), total=len(rows), aa=len(base),
                      abba=len(test)-rev, baab=rev, aa_baab=sum(int(r['reverse']) for r in base))
        flags=[]
        if arm in OMISSIONS: flags.append('diagnostic')
        if arm == 'Z': flags.append('clone')
        if len(test)<3: flags.append('count')
        if len(base)<3: flags.append('control')
        if rev in (0,len(test)): flags.append('order')
        if result['aa_baab'] in (0,len(base)): flags.append('control-order')
        def median(rows,k):
            if rows and all(r.get(k,'')!='' for r in rows):
                return st.median(float(r[k]) for r in rows)
        def noise(k):
            if base and all(r.get(k,'')!='' for r in base):
                return max(abs(float(r[k])) for r in base)
        gain='gain_'+primary
        bound=noise(gain)
        result['aa_abs_ms']=bound
        if test:
            gains=[float(r[gain]) for r in test]
            diff=st.median(gains)
            pct=st.median(100*g/float(r['A_'+primary]) for g,r in zip(gains,test))
            result.update(A_ms=median(test,'A_'+primary),X_ms=median(test,'X_'+primary),
                          gain_ms=diff,gain_pct=pct,lo_ms=min(gains),hi_ms=max(gains),
                          fwd_ms=median([r for r in test if r['reverse']=='0'],gain),
                          rev_ms=median([r for r in test if r['reverse']=='1'],gain))
            if bound is None or diff <= bound: flags.append('noise')
            if diff < .5 and pct < 3: flags.append('size')
            if min(gains) <= 0: flags.append('mixed')
            for m in ('main_v_ms','main_f_ms','mirror_v_ms','mirror_f_ms','cloud_f_ms','foliage_f_ms',
                      'condensation_f_ms','fps','p95','p99','worst','gt50','gt100','allocated_mib','encode_ms'):
                result['gain_'+m]=median(test,'gain_'+m)
                result['aa_'+m]=noise('gain_'+m)
                if m in ('fps','p95','worst'):
                    result['A_'+m]=median(test,'A_'+m)
                    result['X_'+m]=median(test,'X_'+m)
                if ((stage and m == 'mirror_f_ms') or (not stage and m in ('p95','worst'))) and result['aa_'+m] is not None:
                    if result['gain_'+m] < -result['aa_'+m]:
                        flags.append(m)
            # Keep the largest sample, never an average of two slot maxima.
            for side in 'AX':
                result[side+'_peak_mib']=max(float(r[side+'_peak_mib']) for r in test)
        result['result']=' '.join(flags) or ('stage-only' if stage else 'check-images')
        yield result

def link_stages(results):
    # Only pair diagnostics within the same workload, arm, view and heat.
    # A stage regression triggers review even if the total improves. No row
    # lacking counters acquires a fabricated pass.
    stages = defaultdict(list)
    for r in results:
        if r['mode']=='stages' and r['series'].endswith('Phase'):
            stages[r['series'][:-5],r['id'],r['arm'],r['heat']].append(r)
    for r in results:
        if r['mode']=='stages':
            continue
        family=re.sub(r'(Fly|Fixed)$','',r['series'])
        counter=stages.get((family,r['id'],r['arm'],r['heat']),[])
        known=[c for c in counter if c['n'] and c['aa'] and c.get('gain_mirror_f_ms') is not None]
        flags=[]
        if any('mirror_f_ms' in c['result'].split() for c in known):
            flags.append('mirror-regression')
        if not any(c['n']>=3 and c['aa']>=3 and min(c['abba'],c['baab'])>0 and 0<c['aa_baab']<c['aa'] for c in known):
            flags.append('stage-limited')
        r['stage_check']=' '.join(flags) or 'reviewed'
        if r['result']=='check-images' and flags:
            r['result']='inspect '+' '.join(flags)
    return results

def main():
    src=Path(sys.argv[1])
    with (src/'pairs.csv').open() as f:
        rows=list(csv.DictReader(f))
    results=link_stages(list(screen(rows)))
    write(src/'gate', {'screen':results})
    for r in results:
        if r['result'] in ('check-images','stage-only'):
            print(r['series'],r['id'],r['arm'],r['heat'],r['n'],r['aa'],round(r['gain_ms'],3),round(r['gain_pct'],2),r['result'])

if __name__=='__main__':
    main()
