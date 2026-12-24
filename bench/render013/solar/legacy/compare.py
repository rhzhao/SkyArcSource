"""Compare full flights by presentedTime and exact camera captures. No interpolation of FPS."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median

PERIODS = ('白天', '黄昏', '落日', '夜间')
IDS = tuple(f'{i:02d}' for i in range(1,57))
SIZES = ('1536','1081','2853','2007')
CONSTANT = 'id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h mist_test full_mirror'.split()

def rows(path):
    with path.open() as src:
        return list(csv.DictReader(src))

def write(path,data):
    with path.open('w',newline='') as dest:
        writer=csv.DictWriter(dest,fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)

def load(path,mode):
    info=json.loads((path.parent/'run.json').read_text())
    assert info['mode']==mode
    data=rows(path/'flight.csv')
    assert tuple(dict.fromkeys(r['id'] for r in data))==IDS
    for r in data:
        assert r['status']=='4' and r['quality']==r['fx']==r['rt']=='1'
        assert r['interrupted']==r['low_power']==r['mist_test']==r['full_mirror']=='0'
        assert tuple(r[k] for k in SIZES_KEYS)==SIZES
        assert int(r['period'])==(int(r['id'])-1)//14
        assert float(r['gpu_end_s'])>float(r['gpu_start_s'])>0
    if mode=='timing':
        times=[float(r['present_s']) for r in data if float(r['t'])>=0]
        assert times[0]>0 and all(a<b for a,b in zip(times,times[1:]))
    else:
        assert len(data)==56 and tuple(sorted(p.stem for p in path.glob('*.png')))==IDS
    return data

SIZES_KEYS=('w','h','out_w','out_h')

def pictures(left,right,out):
    from PIL import Image
    import numpy as np
    data=[]
    for a,b in zip(load(left,'photos'),load(right,'photos')):
        i=a['id']
        diff=[k for k in CONSTANT if a[k]!=b[k]]
        files=[p/(i+'.png') for p in (left,right)]
        h=[hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
        rgb=[]
        for file in files:
            with Image.open(file) as image:
                assert image.size==(2853,2007)
                rgb.append(np.asarray(image.convert('RGB'),dtype=np.int16))
        delta=np.abs(rgb[0]-rgb[1])
        worst=delta.max(axis=2)
        data.append(dict(id=i,scene=a['scene'],period=a['period'],t=a['t'],mismatch=' '.join(diff),
            legacy_pending=a['streaming'],a1_pending=b['streaming'],changed=int((worst>0).sum()),
            over8=int((worst>8).sum()),peak=int(worst.max()),mae=round(float(delta.mean()),5),
            legacy_sha=h[0],a1_sha=h[1]))
    write(out/'pictures.csv',data)
    failed=[(r['id'],r['mismatch']) for r in data if r['mismatch']]
    print('pose mismatch',failed,'pending',[(r['id'],r['legacy_pending'],r['a1_pending']) for r in data if r['legacy_pending']!='0' or r['a1_pending']!='0'])

def intervals(rows):
    timeline=[]
    for a,b in zip(rows, rows[1:]):
        if a['id']!=b['id'] or float(a['t'])<0: continue
        gap=1000*(float(b['present_s'])-float(a['present_s']))
        assert gap>0
        stable=a['thermal'] if a['thermal']==b['thermal'] else None
        timeline.append((a,b,stable,gap))
    return timeline

def stats(intervals):
    gaps=[r[3] for r in intervals]
    pp=sorted(gaps)
    return dict(fps=1000/mean(gaps),p95=pp[math.ceil(.95*len(gaps))-1],longest=max(gaps),
        seconds=sum(gaps)/1000,intervals=len(gaps),peak_mib=max(int(r[1]['allocated_bytes']) for r in intervals)/1048576,
        median_gpu_span=median((float(r[1]['gpu_end_s'])-float(r[1]['gpu_start_s']))*1000 for r in intervals),
        median_drawable=median(float(r[1]['drawable_ms']) for r in intervals),
        median_encode=median(float(r[1]['encode_ms']) for r in intervals),
        stream_pct=100*mean(int(r[1]['streaming']) for r in intervals))
def compare(a,b,**tags):
    return dict(tags,**{'legacy_'+k:round(v,4) for k,v in a.items()},
        **{'a1_'+k:round(v,4) for k,v in b.items()},
        delta_fps=round(b['fps']-a['fps'],3),delta_pct=round(100*(b['fps']/a['fps']-1),2))

def timed(left,right,out):
    paths=left,right
    raw=[load(p,'timing') for p in paths]
    traces=[intervals(r) for r in raw]
    result=[{(r['id'],r['period']):r for r in rows(p/'results.csv')} for p in paths]
    assert result[0].keys()==result[1].keys()
    allstats=[stats(t) for t in traces]
    for v,summary in zip(allstats,result):
        v['worst_1s']=min(int(summary[i,PERIODS[(int(i)-1)//14]]['worst_1s']) for i in IDS)
    fields='fps worst_1s p95 p99 longest thermal_min thermal_max gpu_med peak_mib streaming_pct drawable_p95 encode_p95'.split()
    details=[]
    for key in result[0]:
        a,b=[d[key] for d in result]
        assert a['scene']==b['scene']
        both=[{k:float(v[k]) for k in fields} for v in (a,b)]
        details.append(compare(*both,id=key[0],period=key[1],scene=a['scene']))
    write(out/'legs.csv',details)
    groups=[]
    for kind,members in [('all',IDS),('city',[r['id'] for r in raw[0] if int(r['city'])]),
                         ('residential',IDS[5::14]),('towers',IDS[6::14]),('transonic',IDS[13::14])]:
        subset=set(members)
        ds=[[r for r in t if r[0]['id'] in subset] for t in traces]
        both=[stats(t) for t in ds]
        for v,summary in zip(both,result):
            v['worst_1s']=min(int(summary[i,PERIODS[(int(i)-1)//14]]['worst_1s']) for i in subset)
        groups.append(compare(*both,scene=kind,heat='all',leg_count=len(subset)))
        # Only compare entire legs entirely in one common thermal state.
        # Keep transitions and unmatched legs in the primary result.
        for h in ('0','1','2'):
            common={i for i in subset if all({r[2] for r in t if r[0]['id']==i}=={h} for t in ds)}
            if not common: continue
            both=[stats([r for r in t if r[0]['id'] in common]) for t in ds]
            for v,summary in zip(both,result):
                v['worst_1s']=min(int(summary[i,PERIODS[(int(i)-1)//14]]['worst_1s']) for i in common)
            groups.append(compare(*both,scene=kind,heat=h,leg_count=len(common)))
    write(out/'summary.csv',groups)
    for g in groups: print(*(g[k] for k in ('scene','heat','leg_count','legacy_fps','a1_fps','delta_fps','legacy_p95','a1_p95','legacy_worst_1s','a1_worst_1s')))
    for r in details:
        if r['id']=='city':print(*(r[k] for k in ('period','legacy_fps','a1_fps','legacy_worst_1s','a1_worst_1s')))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('timing','photos'))
    for name in ('left','right','out'):parser.add_argument(name,type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    (timed if args.mode=='timing' else pictures)(args.left,args.right,args.out)
