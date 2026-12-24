"""Nora read-only review. Reaggregate FX12 and verify a narrow ROI on selected original PNGs."""
import csv, json, math, os, hashlib
from pathlib import Path
from PIL import Image
out=Path(__file__).resolve().parent
os.environ['TMPDIR']=str(out)
D=out.parents[1]
stock=D/'stock'
FX=D/'jobs/FX12'
def read(p):
    with p.open(newline='') as f:
        data=list(csv.DictReader(f))
    tab={int(r['frame']):r for r in data}
    assert len(tab)==len(data)
    return tab
def emit(name,data):
    with (out/name).open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(data[0]))
        wr.writeheader()
        wr.writerows(data)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def rgb(u,v):
    return tuple(i-j for i,j in zip(u,v))
def peak(d):
    return max(map(abs,d))
def motion(p,q):
    return math.dist([float(p[k]) for k in ('cx','cy','cz')],[float(q[k]) for k in ('cx','cy','cz')])
def summary(tag,data,k):
    print(tag,len(data),'px,>2,>8,>32,alpha',*[sum(int(r[k+c]) for r in data) for c in ('px','gt2','gt8','gt32','alpha')],'peak',max(int(r[k+'peak']) for r in data),'AA px',sum(int(r[k.replace('AB','AA')+'px']) for r in data))
meta=json.loads((stock/'run/Checked-photo-2-base/inputs.json').read_text())
sets={}
sources={}
route_hash=sha(stock/'frozen/graphics/src/apple/route/nora.rs')
fields='serial id frame t x y z cx cy cz speed agl bank throttle gear lib quality period'.split()
for name in ('roofB','candidate','roofM03stable','lakeexit'):
    directory=FX/name
    audit=json.loads((directory/'summary.json').read_text())
    t,f,g=(read(directory/(p+'.csv')) for p in ('timeline','frames','adjacent'))
    sets[name]=t,f,g
    wanted=[150,*range(252,277),*range(424,560 if name=='candidate' else 630)]
    assert list(t)==list(range(-60,630)) and list(f)==wanted and list(g)==[i for i in wanted if i-1 in f]
    assert [i for i,r in t.items() if r['B_skip']=='1']==([] if name=='roofM03stable' else list(range(557,630)))
    assert all(t[i]['id']==('03' if i<467 else '04') for i in range(424,630))
    assert all(t[i]['photo']==id for i,id in [(429,'03'),(504,'04')])
    for arm,val in audit['runs'].items():
        p=Path(val['path'])
        src=json.loads((p/'run.json').read_text())
        assert src['aircraft']=='Arc07' and src['route']==route_hash and src['spec']==val['spec'] and src['exe']==val['exe']
        assert src['libs']==meta['sources' if val['key'] in ('B','M03stable') else 'control']
        assert (p/'log').read_text().count('211 clear elided mirror')==sum(int(r[arm+'_skip']) for r in t.values())
        if p not in sources:
            sources[p]=read(p/'raw.csv')
        raw=sources[p]
        assert list(raw)==list(t)
        for i,r in raw.items():
            assert abs(float(r['t'])-i/30)<1e-5 and r['lib']=='clear_dusk' and r['quality']==r['period']=='1'
            assert all(r[k]==t[i][k]==sets['roofB'][0][i][k] for k in fields)
            assert all(r[k]==t[i][arm+'_'+k] for k in ['pending','proof','skip','planar'])
    assert all(r['A_sha256']==r['A2_sha256']==sets['roofB'][1][i]['A_sha256'] for i,r in f.items())
    print(name,'B hashes differ from roofB (SEA vs A)', [i for i,r in f.items() if r['B_sha256']!=sets['roofB'][1][i]['A_sha256' if name=='lakeexit' else 'B_sha256']])
    for tab,k in ((f,'AB_'),(g,'dAB_')):
        summary(name+' '+k,tab.values(),k)
    print('pending split among captures AB/AA',*[ [i for i,r in f.items() if r['pending_'+field+'_split']=='1'] for field in ('AB','AA')])
print('raw passes',len(sources))
t,f,g=sets['roofB']
for a,b in [(429,504),(557,559),(557,629)]:
    summary(f'{a}-{b}',[f[i] for i in range(a,b+1)],'AB_')
    summary(f'{a-1}->{a} through {b}',[g[i] for i in range(a,b+1)],'dAB_')
summary('429->504 only',[g[i] for i in range(430,505)],'dAB_')
print('maximum motion change across all pairs',max((abs(float(r['motion_B_mae'])-float(r['motion_A_mae'])),i) for i,r in g.items()))
print('camera extrema',min(motion(t[i],t[i-1]) for i in range(425,630)),max(motion(t[i],t[i-1]) for i in range(425,630)))
key=[]
for i in range(425,630):
    row={k:t[i][k] for k in 'frame t id cx cy cz agl bank A_pending B_pending A_planar B_planar B_skip'.split()}
    row['camera_step_m']=round(motion(t[i],t[i-1]),6)
    for tab,cols in ((f,'AB_px AB_gt2 AB_gt8 AB_peak AB_x AB_y'),(g,'dAB_px dAB_gt2 dAB_gt8 dAB_peak dAB_x dAB_y dAB_mae motion_A_mae motion_B_mae')):
        row.update({k:tab[i][k] for k in cols.split()})
    row['hash_B_eq_M03']=int(f[i]['B_sha256']==sets['roofM03stable'][1][i]['B_sha256'])
    row['hash_B_eq_check']=int(f[i]['B_sha256']==sets['candidate'][1][i]['B_sha256']) if i<560 else ''
    row['hash_A_eq_SEA']=int(f[i]['A_sha256']==sets['lakeexit'][1][i]['B_sha256'])
    key.append(row)
emit('nora.csv',key)
def crop(i,arm,x,y,n):
    tag,source,label=arm
    p=stock/'nora'/tag/f'frame-{i:04}.png'
    assert sha(p)==sets[source][1][i][label+'_sha256']
    with Image.open(p) as im:
        assert im.mode=='RGBA' and im.size==(1536,1081)
        return list(im.crop((x-n,y-n,x+n+1,y+n+1)).convert('RGB').getdata())
a=('A-1-1-strip-roof','roofB','A2')
b=('B-1-1-strip-roof','roofB','B')
m=('M03stable-1-1-strip-roof','roofM03stable','B')
c=('B-1-1-strip-check','candidate','B')
s=('SEA-1-1-strip-late','lakeexit','B')
roi=[]
for x,y,lo,hi in [(1200,150,486,490),(1178,240,556,560)]:
    radius=32
    prev=None
    for i in range(lo,hi+1):
        A,B,M=(crop(i,arm,x,y,radius) for arm in (a,b,m))
        if i in (487,488,489,557,558,559):
            assert crop(i,c,x,y,radius)==B and crop(i,s,x,y,radius)==A
        assert B==M
        j=len(A)//2
        residual=[rgb(v,u) for u,v in zip(A,B)]
        row=dict(frame=i,x=x,y=y,A=A[j],B=B[j],M03=M[j],B_minus_A=residual[j],n65=sum(peak(r)>0 for r in residual),peak65=max(map(peak,residual)),dA='',dB='',dB_minus_dA='',dpeak65='')
        if prev is not None:
            row.update(dA=rgb(A[j],prev[0]),dB=rgb(B[j],prev[1]),dB_minus_dA=rgb(residual[j],prev[2][j]),dpeak65=max(peak(rgb(v,u)) for u,v in zip(prev[2],residual)))
        prev=A[j],B[j],residual
        roi.append(row)
emit('roi.csv',roi)
