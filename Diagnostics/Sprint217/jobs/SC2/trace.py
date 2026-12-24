"""SC2. Read only 211 historical CSVs and analytically evaluate 216's four routes.
All outputs in this script's own directory. No render or build."""
from pathlib import Path
from math import sqrt, sin, cos, radians, floor, hypot
from statistics import median
from csv import DictReader, DictWriter

J = Path(__file__).resolve().parent
M = J.parents[2] / "Materials211"
LEGS = {20:(2930,195,-340,183,3,19,5),
        21:(2670,263,-2530,185,-19,15,7),
        27:(2910,580,-1170,184,-8,22,5),
        28:(1850,690,1390,200,4,16,12)}
def read(path):
    with path.open() as f:
        return list(DictReader(f))
def save(name, rows):
    with (J / name).open('w') as f:
        out = DictWriter(f, list(rows[0]))
        out.writeheader()
        out.writerows(rows)
def normalize(v):
    s=hypot(*v)
    return [x/s for x in v]
def cross(a,b):
    x,y,z=a
    p,q,r=b
    return (y*r-z*q,z*p-x*r,x*q-y*p)
def dot(a,b):
    return sum(x*y for x,y in zip(a,b))
def route(leg, i, day=False):
    """Double precision transcription. No assertion of exact f32 snaps near ties."""
    t=i/30
    x,y,z,s,yaw,pitch,_=LEGS[leg]
    if leg==28:
        a=min(10,max(0,t-1))
        z-=10*a*a+200*max(0,t-11)
    z-=s*t
    yaw,pitch=map(radians,(yaw,pitch))
    eye=(x-36*sin(yaw)*cos(pitch), y+36*sin(pitch), z+36*cos(yaw)*cos(pitch))
    sun=normalize((.63,.92,.42) if day else (-.46,.162,-1))
    right=normalize(cross(sun,(0,1,0)))
    projected=[dot(axis,eye)/12 for axis in (right,cross(right,sun),sun)]
    # world.rs skips fully submerged cells. IDs are nominal and do not imply a tile exists.
    return dict(id=leg-14 if day else leg, tick30=i, ms=round(t*1000),z=round(z,4),
                nominal_id=(floor(z/1024)+24)*48+floor(x/1024)+24,
                snap=' '.join(str(round(c)) for c in projected),
                min_half_cell_margin_m=round(min(abs(c-floor(c)-.5)*12 for c in projected),6))
def pose(leg, i, day=False):
    a,b=route(leg,i-1,day),route(leg,i,day)
    b.update(cross=int(b['nominal_id']!=a['nominal_id']),snap_change=int(b['snap']!=a['snap']))
    return b
def max30(rows):
    return max((rows[i:i+30] for i in range(len(rows)-29)),
               key=lambda w:sum(r['gpu_ms'] for r in w))
def q(values,f):
    v=sorted(values)
    ix=(len(v)-1)*f
    return round(v[int(ix)]+(v[min(len(v)-1,int(ix)+1)]-v[int(ix)])*(ix%1),6)
def fmt(rows,scope):
    pending=sum(r['post_pending'] for r in rows)
    delta=sum(r['allocated_d']!=0 for r in rows)
    p=max(rows,key=lambda r:r['gpu_ms'])
    c=max(rows,key=lambda r:r['encode_ms'])
    return dict(batch=rows[0]['batch'],run=rows[0]['run'],arm=rows[0]['arm'],id=rows[0]['id'],scope=scope,
        first=rows[0]['ms'],last=rows[-1]['ms'],n=len(rows),cross=sum(r['cross'] for r in rows),
        snaps_model=sum(r['snap_change'] for r in rows),pending=pending,
        alloc_changed=delta,pair_idle=sum(r['pre_pending']==0 and r['post_pending']==0 for r in rows),
        gpu_sum=round(sum(r['gpu_ms'] for r in rows),6),
        gpu_median=q([r['gpu_ms'] for r in rows],.5),gpu_p95=q([r['gpu_ms'] for r in rows],.95),
        gpu_p99=q([r['gpu_ms'] for r in rows],.99),gpu_peak=p['gpu_ms'],peak_ms=p['ms'],
        peak_pre=p['pre_pending'],peak_post=p['post_pending'],peak_alloc_d=p['allocated_d'],
        peak_encode=p['encode_ms'],cpu_p95=q([r['encode_ms'] for r in rows],.95),
        cpu_peak=c['encode_ms'],cpu_peak_ms=c['ms'],cpu_peak_gpu=c['gpu_ms'])
def load():
    modeled=[]
    for leg, cfg in LEGS.items():
        for day in (False,True):
            modeled.extend(pose(leg,i,day) for i in range(-60,cfg[-1]*30))
    save('poses.csv',modeled)
    summary=[]
    raw=[]
    for batch,legs in [('checked_flight',[27,28]),('city_flight',[20,21])]:
        paths=sorted((M/batch).glob('*/*/raw.csv'))
        assert len(paths)==8
        for path in paths:
            run=path.parent.parent.name+'/'+path.parent.name
            data=read(path)
            assert all(r['quality']=='2' and r['lib']=='hardware' and r['weather']==r['vis']==r['heat']=='0'
                       and r['arm']==run[-1] and int(r['serial'])==j+1 for j,r in enumerate(data))
            for leg in legs:
                take=[r for r in data if int(r['id'])==leg]
                assert len(take)==30*(LEGS[leg][-1]+2)
                records=[]
                for i,r in enumerate(take):
                    prev=take[i-1] if i else None
                    item=pose(leg,i-60)
                    assert int(r['ms'])==item['ms']
                    item.update(batch=batch,run=run,arm=run[-1],serial=int(r['serial']),
                        gpu_ms=float(r['gpu_ms']),encode_ms=float(r['encode_ms']),
                        allocated=int(r['allocated']),
                        allocated_d=int(r['allocated'])-int(prev['allocated']) if prev else '',
                        pre_pending=int(prev['pending']=='true') if prev else '',
                        post_pending=int(r['pending']=='true'))
                    raw.append(item)
                    if i>=60:
                        records.append(item)
                scopes={'formal':records,'entry0':records[:6],'entry1':records[6:15],
                        'rest':records[15:],'worst30':max30(records),
                        'grid':[r for r in records if r['cross']]}
                if leg==28:
                    scopes['t7800..9100']=[r for r in records if 7800<=r['ms']<=9100]
                summary.extend(fmt(v,k) for k,v in scopes.items())
    save('historical.csv',raw)
    save('windows.csv',summary)
    times=[]
    for leg in (27,28,20,21):
        subset=[r for r in raw if r['id']==leg and r['ms']>=0]
        print('pre/post false counts',leg,len(subset),
              sum(r['pre_pending']==0 for r in subset),sum(r['post_pending']==0 for r in subset))
        groups={}
        for r in subset:
            groups.setdefault((r['ms'],r['arm']),[]).append(r)
        for (ms,arm),g in sorted(groups.items()):
            assert len(g)==4
            times.append(dict(id=leg,ms=ms,arm=arm,n=4,pre=sum(r['pre_pending'] for r in g),
                post=sum(r['post_pending'] for r in g),
                alloc_delta_min=min(r['allocated_d'] for r in g),alloc_delta_max=max(r['allocated_d'] for r in g),
                med_gpu=q([r['gpu_ms'] for r in g],.5),med_cpu=q([r['encode_ms'] for r in g],.5),
                nominal_id=g[0]['nominal_id'],cross=g[0]['cross'],snap_model_change=g[0]['snap_change']))
    save('by_pose.csv',times)
    fixed=[]
    for name in ('AA-time-2','AA-time-2-check','Checked-time-2','Checked-time-2-city'):
        data=read(M/'run'/name/'raw.csv')
        for id in (27,13,28,14,20,6,21,7):
            for arm in 'AB':
                rows=[r for r in data if int(r['id'])==id and r['arm']==arm]
                if not rows: continue
                assert all(r['pending']=='false' and r['lib']=='hardware' and r['quality']=='2'
                           and r['weather']==r['vis']==r['heat']=='0' for r in rows)
                gpu=[float(r['gpu_ms']) for r in rows]
                fixed.append(dict(name=name,id=id,arm=arm,n=len(rows),ms=rows[0]['ms'],
                    median_gpu=q(gpu,.5),p95_gpu=q(gpu,.95),max_gpu=max(gpu)))
    save('fixed.csv',fixed)
    probe=M/'run/AA-stream-1'
    measured=read(probe/'stream.csv')
    stream=read(probe/'raw.csv')
    assert len(measured)==len(stream)==420
    for i,(r,s) in enumerate(zip(measured,stream)):
        assert int(r['seq'])==i and int(s['serial'])==i+1
        assert s['quality']=='1' and int(s['ms'])<2000
    for leg in (20,21,28,6,7):
        subset=[r for r,s in zip(measured,stream) if int(s['id'])==leg]
        print('q1',leg,'n',len(subset),'pending/full/worker/stale/uploads/rejected/noUpload',
              [sum(int(r[k]) for r in subset) for k in ('pending','queue_full','gen_worker','stale','uploads','rejected')],
              sum(int(r['uploads'])==0 for r in subset))
    for leg in (27,28,20,21):
        for day in (False,True):
            subset=[r for r in modeled if r['id']==leg-14*day and r['ms']>=0]
            print('model',leg-14*day,[(r['ms'],r['nominal_id']) for r in subset if r['cross']],
                  'snaps',sum(r['snap_change'] for r in subset),'of',len(subset),
                  'min tie margin m',min(r['min_half_cell_margin_m'] for r in subset))
        for scope in ['worst30','formal','grid','t7800..9100']:
            w=[r for r in summary if r['id']==leg and r['scope']==scope]
            if not w:continue
            print(leg,scope, 'total/cross/pending/pair_idle/alloc_changed/peak_pre/peak_post',
                  [sum(r[k] for r in w) for k in ('n','cross','pending','pair_idle','alloc_changed','peak_pre','peak_post')])
            for arm in 'AB':
                a=[r for r in w if r['arm']==arm]
                print(arm, 'start', [r['first'] for r in a], 'peaks',[r['peak_ms'] for r in a],
                      'med sum/peak/cpu_at_peak/cpup95/peakcpu',*[round(median(r[k] for r in a),3) for k in ('gpu_sum','gpu_peak','peak_encode','cpu_p95','cpu_peak')])
if __name__=='__main__':
    load()
