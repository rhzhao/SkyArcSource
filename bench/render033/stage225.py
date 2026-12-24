"""Fixed-clock GPU stages, never mixed with real-time presentation FPS."""
from evidence import *
from statistics import median, fmean
import math
names={'Survey and flight':'main','Planar reflection':'mirror','Articulated aircraft sunlight':'airshadow','Foliage sunlight':'trees','Cloud volume':'cloud','Edge AA and grade':'grade','Composite':'composite'}
metrics=['gpu']+[v+'_'+k for v in names.values()for k in 'fv']
def stages(item):
    case=nr/item['folder'];d=case/'data'
    require(item['mode']=='nora-stages' and item['q']==1 and item['arm'] in ('A','S'),'diagnostic expected')
    by=defaultdict(dict)
    for r in rows(d/'stages.csv'):
        index=int(r['repeat'])
        stage=r['stage']
        require(1<=index<=690 and stage in names and stage not in by[index],'duplicate or invalid stage')
        by[index][stage]=r
    data=[]
    fl,no,rt=[rows(d/f) for f in ('flight.csv','nora.csv','route218.csv')]
    require(len(fl)==len(no)==len(rt)==len(by)==690,'incomplete pass data')
    for i,(f,n,r) in enumerate(zip(fl,no,rt),1):
        require(f['status']=='4'and f['id']==n['id'] and int(r['serial'])==int(n['serial'])==i,'frame identity')
        require(all(z['id']==f['id']for z in by[i].values()) and 'Survey and flight' in by[i] and 'Composite' in by[i],'incomplete markers')
        require(int(n['planar'])==int(r['planar'])==int('Planar reflection' in by[i]) and r['hidden_sea']=='0','mirror mismatch')
        require(r['library_origin']==item['origin'] and int(r['library'])==item['lib'],'wrong library')
        t=sw['ticks']
        pose=tuple(f[j]for j in 'id period t x y z speed mach bank yaw pitch rt fx w h out_w out_h quality weather'.split())+tuple(n[j]for j in 'cx cy cz agl gear aircraft throttle planar'.split())
        vals=dict(run=item['run'],folder=item['folder'],arm=item['arm'],period=item['p'],slot=i,index=i-61,t=f['t'],id=f['id'],thermal=f['thermal'],power=n['battery_state'],pending=int(f['streaming']),uploads=int(n['uploads']),charged=int(n['charged_bytes']),gpu=(t(f['gpu_end_s'])-t(f['gpu_start_s']))/100000)
        for stage,x in by[i].items():
            for z in 'vf':
                v=float(x[z+'_ms'])
                require(v>=0 and math.isfinite(v),'invalid duration')
                vals[names[stage]+'_'+z]=v
        data.append((pose,vals))
    return data
def analyze(check=False):
    table=[];detail=[];overview=[];by=defaultdict(list)
    for path in sorted(outdir.glob('pass*.json')):
        item=load(path)
        if check:require(item==validate(item['folder']),'stage drift')
        extra(item)
        g=item['folder'].rsplit('-',1)[0]
        by[g].append(item)
    for g,items in sorted(by.items()):
        seq=g.split('-')[-1]
        order=seq.replace('B','S')
        require(seq in ('ABBA','BAAB') and all(v['folder']==g+'-'+str(i)+order[i-1] for i,v in enumerate(items,1)),'role changed')
        require(len({(x['p'],x['q'],x['content'],x['lib'])for x in items})==1,'content')
        p=items[0]['p'];data=[stages(r)for r in items]
        for d0 in data:table.extend(dict(block=g,**z) for _,z in d0)
        if len(data)<4:continue
        entries=[]
        for together in zip(*data):
            require(len({k for k,_ in together})==1,'pose mismatch')
            samples=[r for _,r in together]
            a=samples[0]
            if a['index']<0:continue
            compatible=len({(r['thermal'],r['power'])for r in samples})==1 and a['thermal']in ('0','1')and a['power']in('1','2','3')
            uploads=len({(r['pending'],r['uploads'],r['charged'])for r in samples})==1
            rec=dict(block=g,period=p,order=order,index=a['index'],t=a['t'],id=a['id'],thermal_match=compatible,upload_match=uploads,quiet=uploads and not (a['pending']or a['uploads']or a['charged']))
            for k in metrics:
                if not all(k in r for r in samples):continue
                for arm in 'AS':
                    rec[arm+'_'+k]=fmean(r[k] for r in samples if r['arm']==arm)
                rec['extra_'+k]=rec['S_'+k]-rec['A_'+k]
            entries.append(rec)
        require(len(entries)==630,'formal count')
        detail.extend(entries)
        for area,lo,hi in [('all',0,21),('steady',1,21),('old_town',7.37,9.6),('east',16.3,17.3),('crest',17.8,18.8),('opening',0,1)]:
            region=[z for z in entries if lo<=float(z['t'])<hi]
            for population in ('all','thermal_match','upload_match','quiet'):
                subset=[z for z in region if population=='all'or z['thermal_match']and z[population]]
                row=dict(block=g,period=p,area=area,population=population,n=len(subset),total=len(region))
                for k in metrics:
                    valid=[v for v in subset if 'extra_'+k in v]
                    row[k+'_n']=len(valid)
                    if not valid:continue
                    for stem in ('A','S','extra'):
                        row[stem+'_'+k]=median(v[stem+'_'+k]for v in valid)
                overview.append(row)
    return {'stage-frames':table,'stage-pairs':detail,'stage-summary':overview}
if __name__=='__main__':
    tables=analyze('export'in sys.argv)
    for r in tables['stage-summary']:
        if r['area']in('all','steady','old_town') and r['population'] in ('all','quiet'):
            print(r['block'],r['area'],r['population'],r['n'],*(f"{k}={r['extra_'+k]:.3f}"for k in ['gpu','main_f','mirror_f','main_v'] if 'extra_'+k in r))
    if 'export'in sys.argv:
        for k,rs in tables.items():c.output(L/(k+'.csv'),rs)
