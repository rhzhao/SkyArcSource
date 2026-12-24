"""Separate same-scene evidence; no substitution of the 22 primary centers."""
from replay4 import *
def supplement(centers):
    guard()
    src=Y/'inputs01'
    pairs=read(src/'pairs.csv')
    points=read(src/'points.csv')
    fields=read(src/'fields.csv')
    lookup={(r['run'],*nums(r,'serial rep'),r['tag']):r for r in fields}
    assert len(lookup)==len(fields)
    points=[r for r in points if r['kind']=='same-scene'and r['tag']=='main']
    observed=defaultdict(list); summary=[];raw=[]
    frames=sorted(set(xy(r)[0]for r in points));assert frames==[322,558]
    for sn in frames:
        ib={}
        for t in range(4):
            k='i02',sn,t
            for tag in ('globals','fine','tiles','traffic','mainZ','main'):
                r=lookup[k+(tag,)];p=D/r['path']
                assert p.is_relative_to(M/'i02')and int(r['bytes'])==p.stat().st_size
                h=digest(p)
                assert h==r['sha256']
                if tag=='main':ib[t]=np.fromfile(p,'u1').reshape(H,W,4)
        for tag in ('globals','fine','tiles','traffic','mainZ','planarZ','rev','cloud','shadow','leaves','planar'):
            assert len({lookup['i02',sn,t,tag]['sha256']for t in range(4)})==1,(sn,tag)
        for a,b in itertools.combinations(range(4),2):
            z=[r for r in pairs if r['kind']=='same-scene' and r['left']==f'i02_{a}'and r['right']==f'i02_{b}' and int(r['serial'])==sn]
            assert len(z)==1
            z=z[0];assert (z['different_inputs'],z['both_stored'],z['mainZ'])==('','1','0')
            sub=ib[b].astype('i2')-ib[a];ys,xs=np.nonzero(np.any(sub,axis=2));n=len(xs)
            assert n==int(z['main'])==(0 if b!=3 else (1 if sn==322 else 6))
            summary.append((sn,a,b,n,z['mainZ'],z['readable_inputs']))
            events=[r for r in points if int(r['serial'])==sn and r['left']==z['left']and r['right']==z['right']]
            assert len(events)==n
            for r,y,x in zip(events,ys,xs):
                q=sn,int(x),int(y)
                assert xy(r)==q
                delta=tuple(int(i)for i in sub[y,x,[2,1,0,3]])
                assert delta==nums(r,'dR dG dB dA')
                assert (ib[a][y,x].tobytes().hex(),ib[b][y,x].tobytes().hex())==(r['b0'],r['b1'])
                observed[q].append((rgba(ib[a][y,x]),rgba(ib[b][y,x]),*delta))
    assert len(observed)==7 and len(points)==21
    for q,ds in sorted(observed.items()):
        assert len(set(ds))==1 and len(ds)==3 and q not in centers
        centers[q]='repeat'
        raw.append((*q,len(ds),*ds[0]))
    table('repeat_raw.csv','serial x y pair_events reference_rgba fourth_rgba dR dG dB dA',raw)
    table('repeat_checks.csv','serial rep_a rep_b main_deltas mainZ_deltas inputs_compared',summary)
    table('all_points.csv','serial x y family',[(*q,v)for q,v in sorted(centers.items())])
    print('separate same-scene 21 events ->',len(observed),'centers',flush=True)
def start(name,quick=False):
    assert name.isalnum()and name not in ['tmp','pilot']
    dest=Q/name;dest.mkdir();os.chdir(dest)
    guard()
    if not quick:locked()
    centers,frames=audit_points()
    supplement(centers)
    labs=('i01','i02','i03','i04')
    inputs(centers,frames,labs)
    if quick:
        for name in ('probe','other_cpu','ground_cpu','grove_cpu'):
            print('reuse pilot tool',name,flush=True)
            subprocess.run(['nice','-n','15',str(Q/'tmp/tool-pilot'/name)],check=True)
    else:project()
    store('replay.sha256')
if __name__=='__main__':start(sys.argv[1],sys.argv[2:]==['quick'])
