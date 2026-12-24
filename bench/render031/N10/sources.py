"""CPU-only. Confirm the four shader sources form a gate x instrumentation matrix."""
from pathlib import Path
import hashlib, mmap, json
from itertools import product
from math import sqrt
import csv

D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
S=Path(__file__).resolve().parents[1]
Q=D/'jobs/DYN/out/q1-Ss2audit-obs-forward'
def sha(data):
    return hashlib.sha256(data).hexdigest()
def section(text,beg,end):
    if text.count(beg)!=1 or text.count(end)!=1:
        raise ValueError((beg,text.count(beg),end,text.count(end)))
    i=text.index(beg)
    return text[i:text.index(end,i)]
def gate(text):
    text=text.split("float town_sun(",1)[1].split("\n}",1)[0]
    return section(text,'    if (dist_5 > 3250.0f) return 1.0f;' if 'const uint sun31=' in text else '    if ((dist_5 > 3250.0)', '    metal::float4 _e57 = g.sun;')
def strip_audit(text):
    remove=[
        section(text,'    metal::float3 p31 = p_24','    CityHit _e60 = city_query(p_24'),
        section(text,'    uint j31=','    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0'),
        ', device metal::atomic_uint* ssCount',
        ', device metal::atomic_uint* ssCount [[buffer(9)]]\n',
        'ssCount, ',
    ]
    for i in (0,1,3,2,4):
        text=text.replace(remove[i],'')
    return text
def matrix(name,b):
    lib={k:(D/'proof'/k/(name+'.metal')).read_text() for k in ('AA','Ss2gate','Ssaudit','Ss2audit')}
    a,g,u,v=lib.values()
    facts={'same_old_gate':gate(a)==gate(u),'same_new_gate':gate(g)==gate(v),
           'only_gate_between_audits':u.replace(gate(u),gate(v))==v,
           'only_probe_over_gate':strip_audit(v)==g,
           'same_city_query':len({section(x,'metal::float2 nativeAny(','CityHit city_ray(') for x in lib.values()})==1,
           'same_shadow_call_and_return':len({tuple(line for line in x.splitlines() if 'CityHit _e60 = city_query(p_24' in line or '0.84 * 1150.0, 1150.0, _e60.d' in line) for x in lib.values()})==1}
    if not all(facts.values()):
        raise ValueError((name,facts))
    return dict(facts,sha256={k:sha(x.encode()) for k,x in lib.items()},AA_in_current_dynlight3_first96MiB=b.find(a.encode(),0,96*1024*1024),
                atomic_adds=v.count('metal::atomic_fetch_add_explicit('),ssCount_bindings=v.count('ssCount [[buffer(9)]]'))
def unit(a):
    scale=sqrt(sum(t*t for t in a))
    return [x/scale for x in a]
def cross(a,b):
    return [a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3)]
def projection(row,sun,w,h,pitch):
    # Rounded ledger AABB only. Grid constants from dynlight3 solar31.rs (mode 1) and kovik.rs.
    d=unit(sun)
    u=unit(cross([0,1,0],d))
    v=cross(d,u)
    center=[64+8*291,96,-5536+8*321]
    pts=list(product(*zip(*[list(map(float,row[k].split(';'))) for k in ('old_min','old_max','new_min','new_max')])))
    def interval(axis,n):
        values=[sum((p-c)*t for p,c,t in zip(pt,center,axis))/pitch+n/2 for pt in pts]
        return [round(min(values),2),round(max(values),2)]
    return dict(sun_y=d[1],x=interval(u,w),y=interval(v,h),size=[w,h])
def main():
    with (D/'bin/dynlight3').open('rb') as file, mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as b:
        result={n:matrix(n,b) for n in ('clear_dusk','daylight','hardware')}
    with (Q/'ledger.csv').open() as f:
        move,=[r for r in csv.DictReader(f) if r['op']=='move']
    result['E_swept_grid_envelope_approx']=[projection(move,[.63,.92,.42],2048,2048,2),
        projection(move,[-.46,.162,-1.],3072,1024,1)]
    result['source_hashes']={str(f):sha(f.read_bytes()) for f in
        [S/'DYN'/name for name in ('identity31.py','seriesid.sh','idcheck.sh','dyncheck.py')]+
        [D/'dynlight3/graphics/src/apple'/name for name in ('dyn_world.rs','scene.rs','trace.rs','frame.rs','pipeline.rs','solar31.rs')]+
        [Q/'pairs.csv',Q/'frames.csv',Q/'ledger.csv',Q.parent.parent/(Q.name+'.log')]}
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    main()
