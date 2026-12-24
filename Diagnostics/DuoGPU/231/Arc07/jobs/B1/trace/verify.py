"""Independent small audit using integer products, global interval sweep and exhaustive same-count pairs."""
from extract import *
from decimal import Decimal
import itertools
def path(name):
    p=(ROOT/name).resolve()
    need(p.parent==ROOT,'only local result paths')
    return p
def run():
    src,calc,src2,calc2,out=[path(s) for s in (sys.argv[1:] or ('rows','results','rows_replay','replay','verification'))]
    need(not out.exists(),'fresh verification directory')
    out.mkdir()
    target=identity()
    for x in [src,src2,calc,calc2]:
        check=js(x/'checks.json')
        need(check['target']==target,'target')
        for key,pin in check['pins'].items():
            # Read only the exact files already examined by the main programs.
            p=Path(key)
            allowed=({R/k for k in ['target.json','spec.json','trace-only.json','data/nora219.json','data/flight.csv','data/route218.csv','data/nora.csv']} |
                    {D/'work/f231/graphics/src/apple'/k for k in ['bench219/F/daylight.metal','scene.rs','pipeline.rs','trial.rs','render.rs']} |
                    {M/('metal-shader-profiler-'+s+'.xml') for s in SCHEMA} |
                    {M/'join2'/(k+'.csv') for k in ('commands','encoders','parts')} |
                    {d/k for d in [src,src2] for k in ['shader-list.csv','intervals.csv','checks.json']})
            need(p in allowed,'unapproved input')
            if str(p) not in PINS:digest(p,pin)
            else:need(PINS[str(p)]==pin,'stored digest changed')
    comparisons={}
    for x,y in [(src,src2),(calc,calc2)]:
        need(set(r.name for r in x.glob('*.csv'))==set(r.name for r in y.glob('*.csv')),'table set')
        for p in sorted(x.glob('*.csv')):
            h=digest(p)
            digest(y/p.name,h)
            comparisons[p.name]=h
    # Sweep through starts in order, retaining only not-yet-expired parts. No shader labels used to choose part.
    parts=defaultdict(list)
    for r in rows(M/'join2/parts.csv'):
        parts[r['channel']].append((int(r['lo']),int(r['hi']),int(r['serial']),r['stage'],r['enc']))
    src_count=0
    sequence=defaultdict(list)
    scene=defaultdict(list)
    with (src/'intervals.csv').open(newline='') as a,(calc/'samples.csv').open(newline='') as b:
        for ln,(r,x) in enumerate(itertools.zip_longest(csv.DictReader(a),csv.DictReader(b)),2):
            need(r and x and ln==int(x['csv_line']),'line coverage')
            src_count+=1
            lo=int(r['start'])
            d=int(r['duration'])
            hi=lo+d
            need((lo,hi,r['name'],r['shader-type'],r['percent-of-kick'])==
                 (int(x['start_ns']),int(x['end_ns']),x['shader'],x['channel'],x['pct_of_kick']),'sample linkage')
            y=Decimal(r['percent-of-kick'])
            T=int(x['part_ns'])
            need(y*T<=d*100<(y+Decimal('0.000000001'))*T,'decimal range')
            if x['channel']=='Fragment' and x['stage']=='Survey and flight':
                scene[int(x['serial'])].append((lo,hi,x['shader'],T))
            sequence[x['channel']].append((lo,hi,int(x['part_lo_ns']),int(x['part_hi_ns']),int(x['serial']),x['stage'],x['enc']))
    for ch,seq in sequence.items():
        pending=iter(sorted(parts[ch]))
        active=[]
        cur=next(pending,None)
        for a,b,*claim in sorted(seq):
            while cur and cur[0]<=a:
                active.append(cur)
                cur=next(pending,None)
            active=[p for p in active if p[1]>a]
            matches=[p for p in active if p[1]>=b]
            need(matches==[tuple(claim)],'global sweep mismatch')
    # Read stage/serial independently from the two CSV tables. Separate raw coverage, never impute a missing interval.
    idx={(int(r['serial']),r['channel']):r for r in rows(calc/'parts_coverage.csv')
         if r['stage']=='Survey and flight' and r['serial']!='508'}
    key_cols=['uploads','charged_bytes','face_draws_submitted','face_tris_submitted','base_draws_submitted','base_tris_submitted']
    def merged(spans):
        sweep=Counter()
        for a,b,n,t in spans:
            sweep[a]+=1
            sweep[b]-=1
        active=previous=result=0
        for when,count in sorted(sweep.items()):
            if active>0:result+=when-previous
            active+=count
            previous=when
        need(active==0,'union coverage')
        return result
    strata=[]
    pairs=[]
    summary={}
    for window,begin,end in [('old',350,423),('east',690,741)]:
        cohort=[idx[s,'Fragment'] for s in range(begin,end+1)]
        for long in (False,True):
            chosen=[]
            durations=Counter()
            fn='facade_fs (1)'
            for row in cohort:
                group=scene[int(row['serial'])]
                df,=[b-a for a,b,n,t in group if n==fn]
                need(df==int(row['facade_fs_ns']) and merged(group)==int(row['union_ns']),'independent coverage')
                if (df>=1000000)!=long:continue
                chosen.append(group)
                for a,b,n,t in group:durations[n]+=b-a
            den=sum(g[0][3] for g in chosen)
            total=sum(merged(g) for g in chosen)
            other=sum(merged([x for x in g if x[2]!=fn]) for g in chosen)
            fs=durations.pop(fn)
            lead,ns=durations.most_common(1)[0]
            strata.append(dict(window=window,facade_ns='>=1000000' if long else '<1000000',serials=len(chosen),part_ns=den,
                               facade_sample_ns=fs,all_union_ns=total,other_union_ns=other,all_union_pct=round(total*100/den,9),
                               other_union_pct=round(other*100/den,9),other_longest_by_sum=lead,other_longest_sample_ns=ns,
                               land_fs_sample_ns=durations['land_fs (38)']))
        entries=[]
        for u,v in itertools.combinations(cohort,2):
            if int(u['uploads']) or int(u['charged_bytes']) or any(u[k]!=v[k] for k in key_cols):continue
            x,y=int(u['facade_fs_ns']),int(v['facade_fs_ns'])
            entries.append(dict(window=window,first=u['serial'],second=v['serial'],t0=u['t'],t1=v['t'],
                  **{k:u[k] for k in key_cols},first_sample_ns=x,second_sample_ns=y,
                  sample_ratio_high_to_low=round(max(x,y)/min(x,y),6),first_stage_ns=u['part_ns'],second_stage_ns=v['part_ns'],
                  abs_stage_diff_ns=abs(int(u['part_ns'])-int(v['part_ns']))))
        summary[window]=dict(pairs=len(entries),at_least_10x=sum(r['sample_ratio_high_to_low']>=10 for r in entries),
                             at_least_100x=sum(r['sample_ratio_high_to_low']>=100 for r in entries))
        pairs+=entries
    write(out/'same_counts.csv',pairs)
    write(out/'strata.csv',strata)
    absent=[]
    for serial in range(792,845):
        f,v=idx[serial,'Fragment'],idx[serial,'Vertex']
        need(f['facade_fs_ns']=='' and int(v['facade_vs_ns'])>0 and int(f['face_draws_submitted'])>0,'missing-label example')
        absent.append(dict(serial=serial,t=f['t'],draws=f['face_draws_submitted'],tris=f['face_tris_submitted'],
           facade_vs_ns=v['facade_vs_ns'],facade_fs_ns=f['facade_fs_ns'],main_fragment_part_ns=f['part_ns']))
    write(out/'missing_facade.csv',absent)
    outlog=dict(same_target=True,byte_equal_csv=comparisons,independent_containment_and_decimal_checks=src_count,
                zero_upload_equal_submitted_counts=summary,missing_facade_serial_n=len(absent))
    (out/'verified.json').write_text(json.dumps(outlog,indent=2)+'\n')
    print('target rows',src_count,'identical CSVs',len(comparisons),'same-count comparisons',summary,'missing labels',len(absent))
if __name__=='__main__':run()
