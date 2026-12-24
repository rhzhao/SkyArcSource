"""Check source identity of the actual host and all shader generation products."""
from common import *
def outputs(base):
    key=sha((str(base)+'\n').encode())[:20]
    path=D/'target'/('native-'+key)/'release/build/sky-arc'
    out={}
    for q in path.glob('*/out/**/*'):
        if not q.is_file():continue
        rel=q.relative_to(next(v for v in q.parents if v.name=='out'))
        if q.suffix in ('.metal','.txt','.rs','.csv','.rg8'):
            assert str(rel) not in out
            out[str(rel)]=q
    return out
def audit():
    root=D/'work/labreloc'
    items=[J/'source.py',J/'common.py',J/'applied.sha256',J/'source.sha256',M/'dreloc-lock.sha256',D/'logs/d3reloc01.log']
    for m,base in ((M/'dreloc-lock.sha256',D),(J/'source.sha256',L),(J/'applied.sha256',root)):
        for p,h in manifest(m,base).items():
            assert sha(p.read_bytes())==h
            items.append(p)
    src=[]
    for base in (L,root):
        paths=base/'graphics/src/apple'
        src.append({str(p.relative_to(paths)):p for p in paths.rglob('*') if p.is_file()})
    assert src[0].keys()==src[1].keys()
    detail=[];changes=set()
    for name in sorted(src[0]):
        x,y=[m[name] for m in src];items+=[x,y]
        hx,hy=sha(x.read_bytes()),sha(y.read_bytes())
        detail.append(('apple',name,hx,hy,int(hx==hy)))
        if hx!=hy:changes.add(name)
    assert changes=={'geometry.rs','review.rs','scene.rs'}
    gen0=outputs(L);gen1=outputs(root)
    assert gen0.keys()==gen1.keys()
    for name,x in sorted(gen0.items()):
        y=gen1[name];items+=[x,y]
        hx,hy=sha(x.read_bytes()),sha(y.read_bytes())
        detail.append(('generated',name,hx,hy,int(hx==hy)))
        assert hx==hy,name
    assert sha(gen1['bench219/F/daylight.metal'].read_bytes())==F
    assert sha(gen1['post.metal'].read_bytes())=='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'
    for label in ('150/01','150/02','152/03','152/04','150/05','152/06','150/07','154/08'):
        name='graphics/assets/atlas'+label+'.z'
        x,y=L/name,root/name;items+=[x,y]
        hx,hy=sha(x.read_bytes()),sha(y.read_bytes());assert hx==hy
        detail.append(('atlas',name,hx,hy,1))
    log=(D/'logs/d3reloc01.log').read_text()
    for v in ['apple::review::arc07_research231','test result: ok. 1 passed; 0 failed','Arc07 ','Scene initialization Completed',
            'daylight=F:'+F, '23 city pages', 'SkyArc A1 Metal hardware RT']:
        assert v in log,v
    assert 'LAB_LINK,' not in log and 'panicked at' not in log
    # This is the host file present at audit time. It differs by design across the two Rust test harnesses.
    native='native-'+sha((str(root)+'\n').encode())[:20]
    hostpath=next((D/'target'/native/'release/build/sky-arc').glob('*/out/sky_arc-????????????????'))
    assert str(hostpath) in log
    items.append(hostpath)
    table('source_match.csv','group,path,old_sha256,new_sha256,equal',detail)
    listed(items,'source_inputs.sha256')
    print(len(src[0]),'Apple source entries, only the three locked files differ')
    print(len(gen0),'generated products identical, including',sum(n.endswith('.metal') for n in gen0),'Metal sources and all 8 geometry inputs compared')
    print('Current instrumented host file',sha(hostpath.read_bytes()))
if __name__=='__main__':audit()
