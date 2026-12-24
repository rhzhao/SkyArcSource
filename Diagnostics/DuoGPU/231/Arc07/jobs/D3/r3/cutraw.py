"""Post-registered D3CUT host receipt check. No host or GPU run. Only input paths below the job's archive."""
from common import *
from raw import validate,loadraw,find
from analyze import region,window
import numpy as np
import zlib
def cut():
    lock=M/'cut1-lock.sha256'
    files={lock,J/'cutraw.py',J/'raw.py',J/'common.py',J/'analyze.py',J/'applied.sha256',R/'expected_f.csv',
           R/'expected_tile.csv',R/'replay1/poses.csv',J/'tile_points.csv',J/'host_files.csv',J/'scope.sha256',C/'context-490.z'}
    lab=D/'work/labcut'
    for manifest,root in [(lock,D),(J/'applied.sha256',lab),(J/'scope.sha256',J)]:
        for r in manifest.read_text().splitlines():
            h,p=r.split('  ',1)
            assert sha((root/p).read_bytes())==h,p
            files.add(root/p)
    for name in ('bench219/F/daylight.metal','geometry.rs','frame.rs','route/nora.rs','trace.rs','v219.rs'):
        p=lab/'graphics/src/apple'/name
        assert p.read_bytes()==(L/name).read_bytes()==(A/name).read_bytes()
        files.add(p);files.add(L/name);files.add(A/name)
    assert sha((A/'bench219/F/daylight.metal').read_bytes())==F
    for label in ('150/01','150/02','152/03','152/04','150/05','152/06','150/07','154/08'):
        key='assets/atlas'+label+'.z'
        p=lab/'graphics'/key
        assert p.read_bytes()==(B/key).read_bytes()==(D/'work/labmac/graphics'/key).read_bytes()
        files.add(p);files.add(B/key);files.add(D/'work/labmac/graphics'/key)
    f=groups(R/'expected_f.csv');t=groups(R/'expected_tile.csv');u=groups(J/'D3CUT.csv')
    assert u=={490:only490()}
    arms=[('d3cut01-f1','F',f),('d3cut01-split','D3CUT',u),('d3cut01-f2','F',f),
          ('r2b-f2','F',f),('r2b-tile','TILE',t),('r2b-f3','F',f)]
    obs=[];arr=[];hashes=[];metadata=[]
    for j,(name,mode,cmd) in enumerate(arms):
        folder=M/name;log=D/'logs'/(name+'.log')
        files.add(log)
        assert 'test result: ok. 1 passed' in log.read_text() and 'LAB_LINK,' not in log.read_text()
        got=validate(name,mode,(490,) if j<3 else fixed,1,1,cmd,files)
        got=[x for x in got if x['serial']=='490']
        assert len(got)==2
        obs.append(got)
        path=folder/'490-0001.bgra';files.add(path)
        a,h=loadraw(path);arr.append(a);hashes.append(h)
        metadata.append((name,mode,len(cmd[490]),sum(x['triangles'] for x in cmd[490]),seqhash(cmd[490]),got[0]['uploads'],got[0]['charged'],got[1]['uploads'],got[1]['charged'],h))
    assert len({sha((M/n/'platform.txt').read_bytes()) for n,_,_ in arms})==1
    for base in (0,3):
        for j in (base,base+1):
            assert float(obs[j][-1]['gpu_end'])<float(obs[j+1][0]['gpu_start'])
            for a,b in zip(obs[j],obs[j+1]):
                assert all(a[k]==b[k] for k in ('t','px','py','pz','eye_x','eye_y','eye_z','role','uploads','charged','rep','origin','rt','planar'))
    for a,b in zip(obs[0],obs[3]):
        assert all(a[k]==b[k] for k in ('t','px','py','pz','eye_x','eye_y','eye_z','role','rep','origin','rt','planar'))
    af,ac,ab,tf,at,tb=arr
    assert np.array_equal(af,ab) and np.array_equal(tf,tb), 'F/F unstable'
    assert np.array_equal(af,tf),'F mismatch across captures'
    assert {r['sha256'] for r in rows(J/'host_files.csv') if r['serial']=='490' and r['mode']=='F'}=={hashes[0]}
    # Use full signed BGRA deltas, irrespective of whether support overlaps.
    pc={(x,y):d for x,y,a,b,d in find(af,ac)}
    pt={(x,y):d for x,y,a,b,d in find(tf,at)}
    old={(int(r['x']),int(r['y'])):tuple(int(r['d'+k]) for k in 'BGRA') for r in rows(J/'tile_points.csv') if r['serial']=='490'}
    assert pt==old
    tags=['same_signed','different_signed','cut_only','tile_only']
    raw=zlib.decompress((C/'context-490.z').read_bytes())
    assert len(raw)==W*H*32
    def owner(x,y):
        off=32*(W*y+x);p=raw[off];i=struct.unpack_from('<I',raw,off+4)[0]
        return p,i,region(p,i)
    logrows=[];gl=defaultdict(Counter);peak=defaultdict(Counter)
    for x,y in sorted(set(pc)|set(pt),key=lambda a:(a[1],a[0])):
        c=pc.get((x,y),(0,0,0,0));q=pt.get((x,y),(0,0,0,0))
        code=tags[0] if c==q else tags[1] if any(c) and any(q) else tags[2] if any(c) else tags[3]
        p,i,r=owner(x,y);inside=int(all(owner(u,v)[2]==r for _,u,v in window(490,x,y,4)))
        for k in ('all',r):
            gl[k][code]+=1;gl[k]['inside_'+code]+=inside
            for k0,d in [('cut',c),('tile',q),('between',[a-b for a,b in zip(c,q)])]:
                peak[k][k0]=max(peak[k][k0],*map(abs,d))
        logrows.append([490,x,y,code,p,i if p else '',r,inside,*af[y,x].tolist(),*ac[y,x].tolist(),*at[y,x].tolist(),*c,*q,*[a-b for a,b in zip(c,q)]])
    table('cut_points.csv','serial,x,y,class,page,first,region,all_base_region_r4,fB,fG,fR,fA,cB,cG,cR,cA,tB,tG,tR,tA,cutB,cutG,cutR,cutA,tileB,tileG,tileR,tileA,cut_minus_tileB,cut_minus_tileG,cut_minus_tileR,cut_minus_tileA',logrows)
    table('cut_regions.csv','region,cut,tile,'+','.join(tags)+','+','.join('inside_'+a for a in tags)+',cut_peak,tile_peak,between_peak',
          [[k,sum(gl[k][a] for a in tags[:3]),sum(gl[k][a] for a in [*tags[:2],tags[3]]),*[gl[k][a] for a in tags],*[gl[k]['inside_'+a] for a in tags],*[peak[k][a] for a in ('cut','tile','between')]] for k in ('all','head','focus','tail','before_page','after_page','none')])
    table('cut_queries.csv','serial,x,y,tile,drift',[[s,x,y,1,0] for s,x,y,*_ in logrows])
    table('cut_proof.csv','run,mode,draws,triangles,ordered_sha256,warm_uploads,warm_bytes,read_uploads,read_bytes,bgra_sha256',metadata)
    listed(files,'cut_inputs.sha256')
    print((J/'cut_regions.csv').read_text())
if __name__=='__main__':cut()
