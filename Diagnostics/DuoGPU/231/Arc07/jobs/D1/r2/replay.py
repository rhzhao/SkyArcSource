"""Offline D1 / round 2. Preflight and generate draw commands, then CPU replay.
Run Python with -B. Only accepts a fresh child of jobs/D1/r2. No cargo."""
import csv, hashlib, json, os, re, subprocess, sys, zlib
from pathlib import Path
from collections import defaultdict
import numpy as np
K=Path(__file__).resolve().parent
J=K.parent
D=J.parents[1]
O=D.parents[1]/'228/F406'
P=O/'jobs/D1'
X=D/'jobs/X1'
D2=D/'jobs/D2/r2'
D3=D/'jobs/D3/r2'
H=Path('/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230')
FIX=[211,325,490,565,610]
NAMES=['F','S1','S10','ST','SQ','W0']
FIELD='serial,page,first_index,end_index,index_bytes,byte_offset,index_count,triangles,draw0,f_draw0,tile_first0,tile_last0'
assert K==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r2')
if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('Use python3 -B, no -O')
os.environ.update(TMPDIR=str(K/'tmp'),PYTHONDONTWRITEBYTECODE='1')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    with p.open() as f: return list(csv.DictReader(f))
def table(name,head,rows):
    with open(name,'x') as f:
        f.write(head+'\n')
        csv.writer(f,lineterminator='\n').writerows(rows)
def dump(name,x):
    with open(name,'x')as f:json.dump(x,f,indent=2,sort_keys=True,allow_nan=False);f.write('\n')
def verify():
    pins={J/'handoff.sha256':'d61b7649ca12096f94179660e806ccb97681a3c6b25e7c4fef16194167865f2b',
          P/'pages.csv':'5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473',
          P/'tiles.csv':'105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894',
          X/'sample.npz':'714a3ac84b95cfdeb2a3a24859a4474b776170175e8324ddac58da9ddda36065',
          X/'fixture.py':'2641fd5fea4b9ab1b8670680a8b5f2da5fe6a7aef79a86309c8ccde1473d4df9',
          D3/'expected_f.csv':'daa170b908379264790b2b0e104afd26d4a0cb341e7398cb3707662e50911e29',
          D3/'expected_tile.csv':'cd6f2c6b9d72b8c103c06913ac97ad1a7bdb9084d90bfd93336fd45b49485f4c',
          D2/'draws.csv':'6897a5201525377efe71531bd9851b387fe58f40d960b3be08aad9a0b8e10461',
          D2/'skip_mask.csv':'7ee0d8721901f0e98f5d8ccf1a258d41beae93c593efe6d3084b5e58822d8410',
          D2/'views.csv':'c68294df7c9bc0b2bc1db1feda05a11439d22eda33791ed0e315b3ac337e3574',
          D/'maclab/fmobile01/observed.csv':'310d87198f8be9777a8075ff85b2c3c6ba073759ca746b0bff0eba08af402016',
          D/'jobs/E1/v7/guard232.rs':'f0513a5bf35f5ac68463336ab16738f7dcfed25128388191face94089779d1db',
          H/'capture-manifest-spec.csv':'b586e2a10d807ae432164d82be0b65f918faf059355782e753c9a762aafcf445'}
    more=['project.rs','validate.rs','run.py','data/build.json','data/inputs.sha256','data/summary.csv','data/views.csv']
    more+=[f'data/owner-{s}.le.z' for s in (325,565,610)]
    for l in (J/'handoff.sha256').read_text().splitlines():
        h,f=l.split('  ',1)
        if f in more:pins[J/f]=h;more.remove(f)
    assert not more
    for p,h in pins.items():assert sha(p)==h,p
    sys.path.insert(0,str(J))
    import run
    previous=run.verify()
    assert previous==(J/'data/inputs.sha256').read_text()
    return previous+''.join(f'{pins[p]}  {p}\n' for p in sorted(pins))
def owner(serial):
    blob=zlib.decompress((J/f'data/owner-{serial}.le.z').read_bytes())
    return np.frombuffer(blob,dtype=[('pg','u1'),('bin','u1'),('tag','i1'),('draw','u1'),('first','<u4'),('z','<f4')]).reshape(1081,1536)
def seam():
    with np.load(X/'sample.npz',allow_pickle=False)as d:
        s={k:d[k]for k in d.files}
    data=np.column_stack([s['page'],s['first'],s['vertex'],s['tag']])[1:]
    table('selected.csv','page,first,i0,i1,i2,tag',data)
    assert len(data)==43871
    # Pick the first actual opaque wall quad with both faces in the R1 full-facade
    # crop and a horizontal or vertical matched edge between distinct winners.
    a=owner(325)[640:736,704:832]
    pairs=set()
    for x,y in ((a[:,:-1],a[:,1:]),(a[:-1],a[1:])):
        ok=(x['pg']==y['pg'])&(abs(x['first'].astype('i8')-y['first'])==3)&(x['tag']==y['tag'])
        for i,j in zip(x[ok],y[ok]):pairs.add((int(i['pg']),int(min(i['first'],j['first']))))
    for i in np.flatnonzero((s['page'][:-1]==s['page'][1:])&(s['face'][:-1]==s['face'][1:])&np.isin(s['tag'][:-1],[40,43,44])):
        key=int(s['page'][i]),int(s['first'][i])
        if key in pairs:
            assert s['first'][i+1]==key[1]+3
            assert np.array_equal(s['vertex'][i,[0,2]],s['vertex'][i+1,[0,1]])
            dump('seam.json',dict(page=key[0],first=key[1],cut_index=key[1]+3,
                 tid=int(i),tag=int(s['tag'][i]),vertices=s['vertex'][i:i+2].tolist()))
            return key[0],key[1]+3
    raise ValueError('failed to find adjacent faces')
def cuts(seq,n,tiles):
    seq=seq.copy()
    for _ in range(n):
        candidates=[(hi-lo,-j)for j,(p,lo,hi,parent,t0,t1)in enumerate(seq)if t1>t0]
        if not candidates:break
        j=-max(candidates)[1]
        p,lo,hi,parent,t0,t1=seq[j]
        t=min(range(t0+1,t1+1),key=lambda t:abs(2*tiles[p][t][0]-hi-lo))
        b=tiles[p][t][0]
        seq[j:j+1]=[(p,lo,b,parent,t0,t-1),(p,b,hi,parent,t,t1)]
    return seq
def command(sn,raw,wd):
    return [(sn,p,lo,hi,wd[p],lo*wd[p],hi-lo,(hi-lo)//3,j,k,t0,t1)
            for j,(p,lo,hi,k,t0,t1)in enumerate(raw)]
def check(seq,base,skipped=()):
    # Check exact no-hole/no-overlap refinement of the allowed original stream.
    # Return the first failure to make corruption controls inspectable.
    j=0
    for orig in base:
        sn,p,lo,hi,w,offset,count,tris,k,_,f,l=orig
        if k in skipped: continue
        x=lo
        while x<hi:
            if j>=len(seq):return 'missing'
            n,q,a,b,wd,off,c,t,order,parent,t0,t1=seq[j]
            if n!=sn or q!=p or parent!=k or order!=j:return 'identity_or_order'
            if wd!=w or off!=a*w:return 'index_width_or_offset'
            if x!=a or b>hi or b<=a or a%3 or b%3:return 'gap_or_overlap'
            if c!=b-a or 3*t!=c or t0<f or t1>l or t1<t0:return 'count_or_tile'
            if skipped and (a,b)!=(lo,hi):return 'changed_retained_draw'
            x=b;j+=1
    return 'ok' if j==len(seq)else 'extra'
def corrupt(base,tile,skip,w0):
    cases=[]
    def test(name,seq,skipped=()):
        result=check(seq,base,skipped)
        assert result!='ok'
        cases.append([name,len(seq),sum(r[7] for r in seq),result])
    # Same cardinality and same page, shift one triangle off its legal interval.
    b=list(map(list,tile));r=b[2];r[2]+=3;r[3]+=3;r[5]+=3*r[4]
    test('tile_shift_one_triangle',b)
    b=list(map(list,base));b[7][5]=88628;test('align_page3_to_four',b)
    b=list(map(list,base));b[7][4]=4;b[7][5]*=2;test('uint32_page3',b)
    b=list(map(list,base));b[0],b[1]=b[1],b[0];test('swap_draws',b)
    b=list(map(list,w0));b.pop(1)
    for j,r in enumerate(b):r[8]=j
    test('extra_offscreen_drop',b,skip)
    b=list(map(list,w0));r=b[-1];r[3]-=3;r[6]-=3;r[7]-=1
    test('trim_survivor',b,skip)
    table('positive-stream.csv','case,draws,triangles,rejection',cases)
def prepare():
    cut=seam()
    widths={int(r['page']):int(r['width']) for r in read(P/'pages.csv')if r['mode']=='Mono'}
    tiles=defaultdict(list)
    for r in read(P/'tiles.csv'):
        p=int(r['page'])
        assert len(tiles[p])==int(r['tile'])
        tiles[p].append((int(r['first_index']),int(r['end_index'])))
    assert len(widths)==22 and sum(map(len,tiles.values()))==455
    frames=[int(r['serial'])for r in read(H/'capture-manifest-spec.csv')]
    assert frames==sorted(set(FIX+list(range(289,349))+list(range(520,580))))
    raw=defaultdict(list)
    for r in read(P/'parent.csv'):
        sn=int(r['serial'])
        if sn not in frames:continue
        p,lo,hi=[int(r[k])for k in ('page','first_index','end_index')]
        t=[i for i,(a,b)in enumerate(tiles[p]) if a>=lo and b<=hi]
        assert tiles[p][t[0]][0]==lo and tiles[p][t[-1]][1]==hi
        raw[sn].append((p,lo,hi,len(raw[sn]),t[0],t[-1]))
    masks={tuple(map(int,r.values())) for r in read(D2/'skip_mask.csv')}
    assert len(masks)==307
    d2=read(D2/'draws.csv')
    assert masks=={tuple(int(r[k])for k in ('serial','page','first','end','tilebox_off'))for r in d2 if int(r['tilebox_off'])}
    rows=[]; costs=[]; full=[]; tiled=[]; wrows=[];d2_check=[]
    for sn in frames:
        base=raw[sn]
        one=cuts(base,1,tiles); small=cuts(base,len(base)//10,tiles)
        alltiles=[(p,*tiles[p][t],k,t,t)for p,lo,hi,k,a,b in base for t in range(a,b+1)]
        seamcut=[]
        if sn==325:
            for p,lo,hi,k,a,b in base:
                if p==cut[0]and lo<cut[1]<hi:
                    t=next(t for t in range(a,b+1)if tiles[p][t][0]<cut[1]<tiles[p][t][1])
                    seamcut.extend([(p,lo,cut[1],k,a,t),(p,cut[1],hi,k,t,b)])
                else:seamcut.append((p,lo,hi,k,a,b))
            assert len(seamcut)==37
        skip={k for p,a,b,k,t0,t1 in base if (sn,p,a,b,1)in masks}
        kept=[r for r in base if r[3]not in skip]
        d2_check.extend((sn,p,k,a,b,(b-a)//3,widths[p],t0,t1+1,int(k in skip))for p,a,b,k,t0,t1 in base)
        arms=[command(sn,x,widths)for x in (base,one,small,alltiles,seamcut,kept)]
        full.extend(arms[0]);tiled.extend(arms[3]);wrows.extend(arms[5])
        if sn==325:corrupt(arms[0],arms[3],skip,arms[5])
        for arm,cmd in enumerate(arms):
            if arm==4 and sn!=325:continue
            assert check(cmd,arms[0],skip if arm==5 else ())=='ok'
            rows.extend((sn,arm,*r[1:])for r in cmd)
            costs.append((sn,NAMES[arm],len(cmd),len(cmd)-len(base),sum(r[7]for r in cmd),
                sum(r[4]*r[6]for r in cmd),sum(r[7]for r in cmd if r[2]!=base[r[9]][1]),
                sum(r[7]for r in cmd if r[8]!=r[9]),sum(r[5]%4!=0 for r in cmd)))
    assert d2_check==[tuple(int(r[k])for k in ('serial','page','draw','first','end','tris','index_bytes','tile_first','tile_end','tilebox_off'))for r in d2]
    for data,f in [(full,'expected_f.csv'),(tiled,'expected_tile.csv')]:
        assert data==[tuple(map(int,r.values()))for r in read(D3/f)]
    table('stream.csv',FIELD.replace('serial,','serial,arm,'),rows)
    table('expected_w0.csv',FIELD,wrows)
    table('cost.csv','serial,arm,draws,delta,triangles,index_payload_bytes,local_primitive_id_changed,draw_ordinal_changed,offset_non4',costs)
    for j,name in enumerate(NAMES):
        table('325-'+name+'.csv',FIELD,((r[0],*r[2:])for r in rows if r[0]==325 and r[1]==j))
    print(f'PASS D3 F={len(full)} ST={len(tiled)} D2 W0={len(wrows)} skips={len(masks)}, E1 frames={len(frames)}',flush=True)
def main():
    if len(sys.argv)!=2 or not re.fullmatch('[A-Za-z][a-zA-Z0-9_-]*',sys.argv[1]):raise SystemExit('python3 -B replay.py NEW_LOCAL_NAME')
    out=K/sys.argv[1];out.mkdir();os.chdir(out)
    pins=verify()
    Path('inputs.sha256').write_text(pins)
    prepare()
    args=json.loads((J/'data/build.json').read_text())
    args[args.index(str(J/'project.rs'))]=str(K/'experiment.rs')
    args[args.index('project')]='experiment'
    dump('build.json',args)
    subprocess.run(args,check=True)
    with open('center.log','x') as f:subprocess.run(['nice','-n','15','./experiment'],stdout=f,check=True)
    assert pins==verify()
    print('PASS CPU replay, frozen inputs verified before and after',flush=True)
if __name__=='__main__':main()
