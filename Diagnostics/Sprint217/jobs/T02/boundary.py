"""Static triage only. Camera/frustum tests cannot authorize a skip."""
from pathlib import Path
import csv,math,struct,re,hashlib,itertools,json
J=Path(__file__).resolve().parent
D=J.parents[1]
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def write(name,data):
    with (J/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
route=D/'lab/graphics/src/apple/route/nora.rs'
track=D/'nora/fit2.csv'
grade=D/'frozen/graphics/assets/atlas148/grade.f32'
for file in [route,track,grade]: print(file,digest(file))
assert '[150, 264, 429, 492]' in route.read_text()
for base in ['AA','M03stable']:
    for name in ['hardware','clear_dusk','daylight','night','nocturnal']:
        p=D/'proof'/base/(name+'.metal')
        s=p.read_text()
        assert s.count('[[texture(8)]]')==1
        prefix=s.split('[[texture(8)]]')[0].rsplit('fragment ',1)[1]
        assert prefix.startswith('sea_fsOutput sea_fs(') and prefix.rstrip().endswith(' reflected')
        assert s.count('reflected.sample(')==4
        print(base,name,digest(p),'only sea_fs texture8 x4')
g=list(struct.iter_unpack('<ff',grade.read_bytes()))
assert len(g)==292*322
def stage(x,z):
    s,t=(x-64)/16,(z+5536)/16
    if not(0<=s<291 and 0<=t<321):return None
    i,j=int(s),int(t)
    u,v=s-i,t-j
    a=i+j*292
    b=g[a+(u>=.5)+292*(v>=.5)][1]
    if not math.isfinite(b):return None
    l,m,n,o=[g[k][1] if math.isfinite(g[k][1]) else b for k in (a,a+1,a+292,a+293)]
    return l*(1-u-v)+m*u+n*v if u+v<=1 else o*(u+v-1)+m*(1-v)+n*(1-u)
for x,z,y in [(2464,-3328,19.6),(1952,-1728,20.8),(1600,-2480,20.85)]:
    assert abs(stage(x,z)-y)<.002
def project(r,x,y,z):
    a,b=map(math.radians,(r['yaw'],r['pitch']))
    dx,dy,dz=x-r['cx'],y-r['cy'],z-r['cz']
    h=dx*math.sin(a)-dz*math.cos(a)
    d=h*math.cos(b)-dy*math.sin(b)
    if d<.55:return False
    half=d*math.tan(math.radians(19.5))
    return abs(dx*math.cos(a)+dz*math.sin(a))<=half*2853/2007 and abs(dy*math.cos(b)+h*math.sin(b))<=half
fit=rows(track)
assert len(fit)==2761
data=[]
for frame in range(-60,630):
    r={k:float(v) for k,v in fit[(frame+60)*4].items()}
    assert abs(r['t']-frame/30)<.00001
    floor=r['y']-r['agl']
    y=stage(r['x'],r['z'])
    proxy='other'
    if abs(floor)<.001:proxy='datum'
    elif y is not None and abs(floor-y)<.001:
        proxy='lake19' if abs(y-19.6)<.001 else 'lake20' if abs(y-20.8)<.001 else 'flow'
    data.append(dict(frame=frame,**r,floor_y=round(floor,4),kovik_y=y,proxy=proxy,
        sea5=int(project(r,304,0,-2703)),lake14=int(project(r,2187,19.6,-3122)),
        lake19=int(project(r,2464,19.6,-3328)),lake20=int(project(r,1952,20.8,-1728)),
        river=int(project(r,1600,20.85,-2480))))
write('frames.csv',data)
def ranges(key):
    for v,group in itertools.groupby(data,key=lambda d:d[key]):
        run=list(group)
        if v: print(key,v,run[0]['frame'],run[-1]['frame'])
for key in ['proxy','sea5','lake14','lake19','lake20','river']:ranges(key)
for n in [150,264,429,492]:
    a=data[n+60]; assert int(a['number'])==[150,264,429,492].index(n)+1
    print('marker',n,a)
for p in sorted((D/'nora').glob('*/ok')):
    if not re.match('^(A|B|SEA)-[01]-[12]-',p.parent.name):continue
    meta=json.loads((p.parent/'run.json').read_text())
    assert meta['route']==digest(route)
    raw=rows(p.parent/'raw.csv')
    assert len(raw)==len(data)
    for a,b in zip(data,raw):
        assert int(b['frame'])==a['frame']
        assert max(abs(float(b[k])-a[k]) for k in 'x y z cx cy cz'.split())<.002
        assert int(b['skip'])+int(b['planar'])<=1
    print(p.parent.name,'skip/planar',*[sum(int(r[k]) for r in raw) for k in ('skip','planar')])
out=[]
for mode in ['photo','weather','motion']:
    d=D/'run'/('Checked-'+mode+'-2-base')
    assert (d/'ok').exists()
    for r in rows(d/'raw.csv'):
        if int(r['id']) not in [10,24,23,27]:continue
        assert r['quality']=='2' and r['lib']=='hardware'
        out.append(dict(mode=mode,**{k:r[k] for k in 'id ms weather vis serial arm sea skip'.split()}))
write('control.csv',out)
for k,group in itertools.groupby(out,key=lambda r:(r['mode'],r['id'])):
    b=[r for r in group if r['arm']=='B']
    print(k,len(b),'B flags',sorted(set((i['weather'],i['vis'],i['skip']) for i in b)))
for f in [0,150,264,429,492]:
    row=data[60+f]
    if f==0: assert row['sea5'] and row['river'] and row['lake19']
    if f==150: assert row['proxy']=='datum' and not row['sea5'] and row['river']
    if f==264: assert row['proxy']=='other' and row['lake19']
    if f==429: assert row['proxy']=='lake19' and not row['lake14'] and row['lake19']
    if f==492: assert row['proxy']=='lake19' and not row['lake19']
print('five geometric counterexamples verified')
