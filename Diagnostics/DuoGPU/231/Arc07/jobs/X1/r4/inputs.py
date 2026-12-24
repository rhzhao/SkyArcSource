"""Arc07 R4. Strict CPU-only reconstruction of the input set and source projection."""
from collections import Counter,defaultdict
from pathlib import Path
import csv,hashlib,io,itertools,json,os,struct,sys,zlib
import numpy as np
R=Path(__file__).resolve().parent
D=R.parents[2]
X=R.parent
O=D.parents[1]/'228/F406'
G=O/'work/f230/graphics'
M=D/'maclab'
S=D/'analysis/x550v1'
F=np.float32
W,H=1536,1081
SN=(314,523,530,534,550)
HASH_F='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
HASH_X='67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
FIELDS=('page','first','tag','face1','draw0','layer','v0','v1','v2')
if not __debug__:raise ValueError('Do not run with -O')
inputs={}
outputs={}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(path,pin=None):
    raw=path.read_bytes()
    sig=sha(raw)
    if pin:assert sig==pin,path.name
    key=os.path.relpath(path,R)
    assert inputs.setdefault(key,sig)==sig
    return raw
def rows(path,pin=None):
    return list(csv.DictReader(io.StringIO(read(path,pin).decode())))
def put(name,data):
    p=R/name
    assert p.parent==R and sys.argv[1:] in ([],['--emit'],['--check'])
    if isinstance(data,str): data=data.encode('utf-8')
    if sys.argv[1:]==['--emit'] and not p.exists():
        with p.open('xb') as f:f.write(data)
    assert p.read_bytes()==data,name
    outputs[name]={'sha256':sha(data),'bytes':len(data)}
def publish(name,values):
    out=io.StringIO()
    w=csv.DictWriter(out,fieldnames=list(values[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(values)
    put(name,out.getvalue())
def count(x):return int(np.count_nonzero(x))
def hx(v):return '%08x'%v
def source(pg,first):return (int(pg)<<24)|(int(first)//3+1)
def pin_map():
    return {name:digest for digest,name in (r.split('  ',1) for r in read(S/'inputs.sha256').decode().splitlines())}
def sample_input():
    points=[r for r in rows(S/'points.csv') if r['layer']=='main']
    keys=sorted(set((int(r['serial']),int(r['x']),int(r['y'])) for r in points))
    assert len(points)==81 and len(keys)==22 and tuple(sorted({s for s,x,y in keys}))==SN
    quad=sorted({(s,x&~1,y&~1) for s,x,y in keys})
    assert len(quad)==14
    grid={s:sorted([(x+i,y+j) for sn,x,y in quad if s==sn for j in range(2) for i in range(2)],key=lambda v:(v[1],v[0])) for s in SN}
    assert sum(map(len,grid.values()))==56
    return points,keys,grid
def load_cameras(serials=SN):
    views=rows(D/'jobs/D2/r2/views.csv')
    poses={}
    for sn in serials:
        r,=[r for r in views if int(r['serial'])==sn]
        vp=r['vp_f32_hex']
        words=np.array([int(vp[i:i+8],16) for i in range(0,128,8)],'<u4')
        poses[sn]=(np.array([r[k] for k in ('px','py','pz')],'<f4'),
                   np.array([r[k] for k in ('eye_x','eye_y','eye_z')],'<f4'),
                   words.view('<f4').reshape(4,4))
    return poses
def load_draws(poses,groups):
    pin=pin_map()
    commands={}
    for root,serials in groups:
        directory=M/root
        def locked(name):
            p=directory/name
            return rows(p,pin[str(p.relative_to(D))])
        observed=locked('observed.csv')
        draws=locked('draws.csv')
        switches=locked('switch.csv')
        for sn in serials:
            obs,=[r for r in observed if int(r['serial'])==sn]
            assert [obs[k] for k in ('rt','planar','role','library','origin','sha')]==['true','true','read','2','F',HASH_F]
            sw,=[r for r in switches if int(r['serial'])==sn]
            assert list(sw.values())[-1]==(HASH_F if root.split('-')[-1][0]=='F' else HASH_X)
            origin,eye,vp=poses[sn]
            assert np.array_equal(np.r_[origin,eye],np.array([obs[k] for k in ('px','py','pz','eye_x','eye_y','eye_z')],'<f4'))
            active=[r for r in draws if int(r['serial'])==sn]
            assert active and all(r['rep']=='0' and r['alternate']=='0' for r in active)
            ds=[tuple(int(r[k]) for k in ('page','first_index','end_index','index_bytes')) for r in active]
            assert commands.setdefault(sn,ds)==ds
    older=rows(O/'jobs/D1/parent.csv','487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b')
    for sn,cmd in commands.items():
        assert [(p,a,e) for p,a,e,w in cmd]==[tuple(int(r[k]) for k in ('page','first_index','end_index')) for r in older if int(r['serial'])==sn]
        assert all(0<=a<e and a%3==e%3==0 for p,a,e,w in cmd)
        assert all(pg<nextp or (pg==nextp and hi<=lo) for (pg,_,hi,_),(nextp,lo,_,_) in zip(cmd,cmd[1:]))
    return commands
def groups():
    return [(f'x550c-{n}',SN) for n in ['F1','B','C','D','F2']]+[(f'xmotion01-{n}',SN) for n in ['F1','D','F2','F3']]+[(f'x550a-{n}',[550]) for n in ['F1','D','N']]

def evidence(points,grid):
    pins=pin_map()
    files={(r['group']+'-'+r['process'],int(r['serial'])):r for r in rows(S/'frames.csv') if r['layer']=='main'}
    observed={}
    labels={}
    normalized=[]
    for root,serials in groups():
        for s in serials:
            p=M/root/'main'/f'{s}-0000.bgra'
            ref=files[root,s]
            assert ref['sha']==pins[str(p.relative_to(D))] and int(ref['bytes'])==W*H*4
            r=read(p,ref['sha'])
            arr=np.frombuffer(r,'u1').reshape(H,W,4)
            batch=np.array([arr[y,x] for x,y in grid[s]])
            observed[root,s]=batch
            labels[root,s]=ref['sha']
            for (x,y),px in zip(grid[s],batch):
                normalized.append(dict(run=root,serial=s,x=x,y=y,B=int(px[0]),G=int(px[1]),R=int(px[2]),A=int(px[3])))
    found=Counter()
    for row in points:
        sn,x,y=map(int,(row['serial'],row['x'],row['y']))
        i=grid[sn].index((x,y))
        a,b=(row['group']+'-'+row[t] for t in ('a','b'))
        delta=observed[b,sn][i].astype('i2')-observed[a,sn][i]
        assert np.any(delta) and delta[[2,1,0,3]].tolist()==[int(row[c]) for c in ('dR','dG','dB','dA')]
        found[row['group'],row['a'],row['b'],sn,x,y]+=1
    # Exhaustively re-evaluate all arm pairs at every sample in these 14 quads.
    classified=[]
    for sn in SN:
        for g in ('x550c','xmotion01'):
            variants=[n.split('-')[1] for n,ss in groups() if n.startswith(g+'-') and sn in ss]
            for a,b in itertools.combinations(variants,2):
                ra,rb=g+'-'+a,g+'-'+b
                diff=(observed[ra,sn]!=observed[rb,sn]).any(1)
                for yes,(x,y) in zip(diff,grid[sn]):
                    n=found[g,a,b,sn,x,y]+found[g,b,a,sn,x,y]
                    assert n==int(yes)
                classified.append(dict(serial=sn,group=g,a=a,b=b,full_equal=int(labels[ra,sn]==labels[rb,sn]),
                    subset_count=count(diff),subset_max_abs=int(np.abs(observed[ra,sn].astype('i2')-observed[rb,sn]).max())))
    return normalized,classified,observed
def project(world,cam):
    origin,eye,v=cam
    p=world-origin
    return (((p[...,0,None]*v[0]+p[...,1,None]*v[1])+p[...,2,None]*v[2])+v[3])
def broad(q,box):
    lo,hi=box
    x,y,z,w=q.astype('<f8').transpose(2,0,1)
    outside=((w<z).all(1)|(z<0).all(1))
    outside|=(((x+w)*768.<lo[0]*w).all(1)|((x+w)*768.>hi[0]*w).all(1))
    outside|=(((w-y)*540.5<lo[1]*w).all(1)|((w-y)*540.5>hi[1]*w).all(1))
    return ~outside

PAD=24
def geometry(cam,commands,grid,serials=SN):
    """Parse each original face once. Project only the five registered submissions."""
    info={s:[] for s in serials}
    info_q={s:[] for s in serials}
    info_v={s:[] for s in serials}
    draws=[]
    pg=0
    extents={s:(np.min(grid[s],0)-PAD,np.max(grid[s],0)+PAD+1) for s in serials}
    pages={int(r['page']):r for r in rows(O/'jobs/D1/pages.csv','5fe20ae70513a7d65f61edda38daf13e2beadb222c71adef9246b66a577cb473') if r['mode']=='Mono'}
    frozen=json.loads(read(X/'r3/coverage.json'))['inputs']
    for layer,atlas in enumerate((150,150,152,152,150,152,150,154),1):
        p=G/f'assets/atlas{atlas}/{layer:02}.z'
        data=zlib.decompress(read(p,frozen[os.path.relpath(p,R)]))
        magic,nf,nv,ni=struct.unpack_from('<8sIII',data)
        assert magic==b'KOVIK005'
        b=np.frombuffer(data,'u1')
        at=20;seen=0;vertices=0;indices=0
        while seen<nf:
            pg+=1;starts=[];total=0
            while total<1000000 and seen<nf:
                n=data[at]
                assert n in (3,4) and data[at+1]<4
                starts.append(at)
                at+=6+12*n+12*int(24<=data[at+2]<=27)
                total+=n;seen+=1
            vertices+=total
            starts=np.asarray(starts,'<i4')
            size=b[starts]
            perface=(size-2).astype('<i4')
            indices+=int(3*perface.sum())
            width=2 if total<=65536 else 4
            assert [int(pages[pg][h]) for h in ('layer','vertices','triangles','width')]==[layer,total,int(perface.sum()),width]
            hit={s:[(i,a,e,w) for i,(p,a,e,w) in enumerate(commands[s]) if p==pg] for s in serials}
            if not any(hit.values()):continue
            v0=np.cumsum(size,dtype='<i4')-size
            head=b[starts[:,None]+6+np.arange(12)].view('<f4')
            cell=np.floor(head[:,[0,2]]/F(448.)).astype('<i4')
            order=np.lexsort((cell[:,1],cell[:,0],b[starts+1]))
            faces=np.repeat(order,perface[order])
            base=v0[faces]
            side=np.r_[np.int32(0),(base[1:]==base[:-1]).astype('<i4')]
            idx=np.stack((base,base+1+side,base+2+side),1).astype('<u2' if width==2 else '<u4')
            vf=np.repeat(np.arange(len(starts),dtype='<i4'),size)
            vo=starts[vf]+6+12*(np.arange(total,dtype='<i4')-v0[vf])
            xyz=b[vo[:,None]+np.arange(12,dtype='<i4')].view('<f4')
            del vf,vo
            for s in serials:
                if not hit[s]:continue
                q=project(xyz,cam[s])
                for j,a,e,w in hit[s]:
                    assert w==width and e<=len(idx)*3
                    lo,hi=a//3,e//3
                    kept=0
                    for t in range(lo,hi,65536):
                        block=q[idx[t:min(hi,t+65536)]]
                        valid=np.flatnonzero(broad(block,extents[s]))
                        if not len(valid):continue
                        slot=t+valid
                        meta=np.empty((len(slot),9),'<i4')
                        meta[:,0],meta[:,1],meta[:,2]=pg,3*slot,b[starts[faces[slot]]+2]
                        meta[:,3],meta[:,4],meta[:,5]=faces[slot]+1,j,layer
                        meta[:,6:9]=idx[slot]
                        info[s].append(meta)
                        info_q[s].append(block[valid])
                        info_v[s].append(xyz[idx[slot]])
                        kept+=len(slot)
                    draws.append(dict(serial=s,draw0=j,page=pg,layer=layer,first=a,end=e,width=w,
                                      triangles=hi-lo,broad=kept,index_sha256=sha(idx[lo:hi].tobytes())))
                del q
            del xyz,idx
        assert (nv,ni)==(vertices,indices)
        del data,b
    assert pg==22
    out={}
    for s in serials:
        d=[r for r in draws if r['serial']==s]
        assert [r['draw0'] for r in d]==list(range(len(commands[s])))
        if info[s]:
            m,q,v=[np.concatenate(b[s]) for b in (info,info_q,info_v)]
            assert np.array_equal(q,project(v,cam[s]))
            assert len(m)==sum(r['broad'] for r in d)
        else:
            m=np.zeros((0,9),'<i4')
            q=np.zeros((0,3,4),'<f4')
            v=np.zeros((0,3,3),'<f4')
        out[s]=(m,q,v)
    draws.sort(key=lambda r:(r['serial'],r['draw0']))
    return out,draws


TRI=np.dtype([('m','<i4',(9,)),('clip','<f4',(3,4)),('world','<f4',(3,3))])
assert TRI.itemsize==120
NEAR=3
def subset():
    points,keys,grid=sample_input()
    poses=load_cameras()
    cmds=load_draws(poses,groups())
    raw,classification,seen=evidence(points,grid)
    read(G/'src/apple/bench219/F/daylight.metal',HASH_F)
    read(D/'jobs/X2/out/x2_daylight.metal',HASH_X)
    for p in ('world/kovik.rs','world.rs','world/survey.rs','apple/geometry.rs','apple/scene.rs'):
        read(G/'src'/p)
    for name in ('main.rs','prepare.py','check550.py'):read(D/'tools/xfull'/name)
    out,draws=geometry(poses,cmds,grid)
    camera=[]
    layout={}
    stream=bytearray()
    for s in SN:
        origin,eye,mat=poses[s]
        camera.append(dict(serial=s,origin=' '.join(str(float(v)) for v in origin),eye=' '.join(str(float(v)) for v in eye),
                           vp_cols_f32_hex=''.join(hx(int(v)) for v in mat.view('<u4').reshape(16))))
        m,q,v=out[s]
        x,y,z,w=q.transpose(2,0,1)
        clipped=((np.abs(x)>w)|(np.abs(y)>w)|(z>w)|(z<0)).any(1)
        seen=np.zeros(len(m),bool)
        for px,py in grid[s]:
            if px%2==py%2==0:
                seen|=broad(q,([px-NEAR,py-NEAR],[px+2+NEAR,py+2+NEAR]))
        t=np.empty(count(seen),TRI)
        t['m'],t['clip'],t['world']=m[seen],q[seen],v[seen]
        data=t.tobytes()
        layout[s]=dict(draws=len(cmds[s]),submitted=sum((e-a)//3 for p,a,e,wid in cmds[s]),
                       candidates=len(t),broad=len(m),broad_clipped=count(clipped),
                       candidates_clipped=count(clipped&seen),offset=len(stream),bytes=len(data),sha256=sha(data),
                       difference_pixels=sum(s==sn for sn,x,y in keys),quad_pixels=len(grid[s]))
        stream.extend(data)
    publish('main_points.csv',points)
    publish('camera.csv',camera)
    publish('draws.csv',draws)
    publish('rgba_evidence.csv',raw)
    publish('pairs.csv',classification)
    put('cohort.z',zlib.compress(stream,6))
    package=dict(layout=layout,pad=PAD,pad_quads=NEAR,source_sidecar_sha256=sha(stream),input_hashes=inputs,artifacts=outputs)
    put('cohort.json',json.dumps(package,indent=2,sort_keys=True)+'\n')
    for s in SN:print(s,layout[s])
def recover():
    meta=json.loads(read(R/'cohort.json'))
    blob=zlib.decompress(read(R/'cohort.z'))
    assert sha(blob)==meta['source_sidecar_sha256']
    out={}
    for sn in SN:
        r=meta['layout'][str(sn)]
        data=blob[r['offset']:r['offset']+r['bytes']]
        assert sha(data)==r['sha256']
        t=np.frombuffer(data,TRI)
        assert len(t)==r['candidates']
        out[sn]=t
    return out
if __name__=='__main__':subset()
