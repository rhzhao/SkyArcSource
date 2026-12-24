"""Join D1 CPU-registered coordinates to the exact frozen vertices of each quad."""
from register import *
def run():
    assert Path.cwd().parent==K
    assert verify()==Path('inputs.sha256').read_text()
    ff=read(Path('ff-points.csv'));host=read(Path('host-points.csv'))
    peaks={nums(r,'serial max_channel') for r in read(Path('host-context.csv'))}
    sel=[r for r in host if nums(r,'serial max_channel')in peaks]+ff
    keys=sorted({nums(r,'serial page first')for r in sel})
    table('face-keys.csv','serial,page,first',keys)
    args=json.loads(Path('build-context.json').read_text())
    args[args.index(str(K/'context.rs'))]=str(K/'faces.rs')
    args[args.index('context')]='faces'
    subprocess.run(args,check=True)
    subprocess.run(['nice','-n','15','./faces'],check=True)
    data=defaultdict(list)
    for r in read(Path('face-inputs.csv')):data[nums(r,'serial page first')].append(r)
    face=defaultdict(set)
    for r in sel:
        key=nums(r,'serial page first')
        a=data[key]
        assert int(a[0]['tag'])==int(r['tag'])
        face[key[0]].add((key[1],int(a[0]['face_first'])))
        v=np.array([[float(row[k])for k in ('sx','sy','depth')]for row in a])
        i,j,k=nums(a[0],'i0 i1 i2')
        v=v[[0,j-i,k-i]]
        p=np.array([int(r['x'])+.5,int(r['y'])+.5])
        u=np.linalg.solve(np.vstack([v[:,:2].T,np.ones(3)]),np.r_[p,1])
        assert u.min()>0 and np.float32(np.dot(v[:,2],u))==np.float32(r['z'])
    for sn in [524,558]:
        assert len(face[sn])==1
        g=[a for k,a in data.items()if k[0]==sn]
        assert len(g)==2 and all(len(r)==4 for r in g)
        assert [r['index']for r in g[0]]==[r['index']for r in g[1]]
    print('PASS independent barycentric solve of all 4 r2b peak points and 11 archived F discrepancies. Each F cluster overlaps one source quad.',sorted(face.items()))
if __name__=='__main__':run()
