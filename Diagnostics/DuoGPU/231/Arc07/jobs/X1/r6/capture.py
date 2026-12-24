"""Authenticate raw N captures and find union of changed pixels by byte comparison."""
from core import *
import numpy as np
def auth():
    read(M/'round6-preregister.md','96602c03c28326867e0fc84bfe088a471d24c1292cf522ecf1d61899434e03d9')
    source=read(T/'witness.metal',NF)
    old=read(D/'work/labw3/graphics/src/apple/bench219/F/daylight.metal',FF)
    assert source.startswith(old)
    for line in read(M/'normal6-lock.sha256',LOCK).decode().splitlines():
        h,p=line.split('  ',1)
        if p.startswith(('work/labw3/','tools/norm6/')):read(D/p,h)
    result=M/'normal6-result-lock.sha256'
    pins={}
    if result.exists():
        raw=read(result)
        for line in raw.decode().splitlines():
            h,p=line.split('  ',1)
            q=D/p
            if q.parent in [M/g for g in GROUPS] and q.name in ['inputs.csv','observed.csv','routes.csv','witness.csv','draws.csv','fixed.txt']:
                read(q,h)
                pins[str(q.relative_to(D))]=h
            elif q in [D/'logs'/(g+'.log') for g in GROUPS]:
                read(q,h)
                pins[str(q.relative_to(D))]=h
        result_sha=sha(raw)
    else:result_sha=None
    for g in GROUPS:
        q=D/'logs'/(g+'.log')
        l=read(q)
        assert b'test result: ok. 1 passed; 0 failed;' in l
    return dict(lock=result_sha,result_pins=pins,source=NF,original=FF)
def checksum(p,n):
    assert p.stat().st_size==n,(p,n)
    h=hashlib.sha256()
    with p.open('rb') as r:
        for block in iter(lambda:r.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def meta(details):
    ps=pages()
    files=[]
    cam={}
    draw={}
    stamps={}
    fixed=set()
    tags=defaultdict(dict)
    seq=[(s,r) for s in SER for r in REPS]
    def sr(x):return int(x['serial']),int(x['rep'])
    for g in GROUPS:
        d=M/g
        def table(name):
            f=d/(name+'.csv')
            stamps[g+'/'+f.name]=sha(read(f))
            return rows(f)
        lines=read(d/'fixed.txt')
        fixed.add(sha(lines))
        fixedkeys={l.split('=')[0]:l.split('=')[1].split(':') for l in lines.decode().splitlines()}
        for i,q in ps.items():
            size,hp,ns,hi,l,zero1,zero2,n,isfac,w=fixedkeys['page'+str(i)]
            assert (q['vertex_sha'],q['index_sha'])==(hp,hi)
            assert (int(n),int(size),int(l),int(ns))==(int(q['vertices']),24*int(q['vertices']),3*int(q['triangles']),3*int(q['triangles'])*int(q['width']))
            assert isfac=='true' and int(q['width'])==(2 if int(w)==0 else 4)
        for name in ['observed','routes','witness']:
            records=table(name)
            assert list(map(sr,records))==seq
            for i,x in enumerate(records):
                s,r=sr(x)
                if name=='observed':
                    assert (x['role'],x['library'],x['origin'],x['sha'],x['rt'],x['planar'])==('read','2','F',FF,'true','true')
                    if r:assert x['uploads']==x['charged']=='0'
                    pose=tuple(x[z] for z in ['t','eye_x','eye_y','eye_z','px','py','pz'])
                    assert cam.setdefault(s,pose)==pose
                elif name=='routes':
                    assert (x['role'],x['mode'],x['library'],x['shader'],x['pages'],x['active_draws'],x['switches'])==('read','F','2',FF,'22','0','0')
                else:
                    assert (x['kind'],x['source'],x['fragment'],int(x['applied']))==('N',NF,'w_facade_N',1+i)
        cmds={pair:[] for pair in seq}
        for x in table('draws'):
            p,a,b,sz,alt=[int(x[z]) for z in ['page','first_index','end_index','index_bytes','alternate']]
            assert p in ps and a%3==b%3==0 and 0<=a<b<=int(ps[p]['triangles'])*3<3*(1<<19)
            assert not alt and sz==int(ps[p]['width'])
            runs=cmds[sr(x)]
            if runs:assert (runs[-1][0],runs[-1][2])<=(p,a//3)
            runs.append((p,a//3,b//3,sz))
        source={pair:{} for pair in seq}
        for x in table('inputs'):
            q=source[sr(x)]
            t=x['tag']
            assert x['stored']=='1' and t in TAGS and t not in q
            q[t]=int(x['rowbytes'])*int(x['rows']),x['sha']
        for s,r in seq:
            assert draw.setdefault(s,cmds[s,r])==cmds[s,r]
            q=source[s,r]
            assert set(q)==set(TAGS)
            for t in TAGS+IMAGES:
                p=fname(g,s,r,t)
                n,pin=q.get(t,((SM if t=='planar' else P)*4,None))
                if t in AUX:assert n==P*AUX[t]*4
                if t in DEPTH:assert n==(P if t=='mainZ' else SM)*4
                dg=checksum(p,n)
                if pin is not None:assert dg==pin,(p,dg,pin)
                tags[g,s,r][t]=dg
                files.append(dict(group=g,serial=s,rep=r,tag=t,bytes=n,sha=dg))
        print('checked',g,len(files),'files to date',flush=True)
    assert len(fixed)==1
    details.update(fixed_sha=next(iter(fixed)),headers=stamps,bytes=sum(x['bytes'] for x in files),files=len(files))
    save('archive.csv',files)
    save('stations.csv',[dict(serial=s,pose=' '.join(cam[s]),draws=len(draw[s]),draw_sha=sha(repr(draw[s]).encode()),
                              **{t:len({tags[g,s,r][t] for g,r in FRAMES}) for t in TAGS+IMAGES}) for s in SER])
    savej('archive.json',details)
    return tags,draw
def blocks(g,s,r,names):
    from contextlib import ExitStack
    sizes={t:AUX.get(t,1) for t in names}
    with ExitStack() as stack:
        streams={t:stack.enter_context(fname(g,s,r,t).open('rb')) for t in names}
        for y in range(0,H,24):
            height=min(24,H-y)
            yield y,{t:np.frombuffer(v.read(4*W*height*sizes[t]),dtype='<u4').reshape(height,W,sizes[t]) for t,v in streams.items()}
        assert all(not v.read(1) for v in streams.values())
def classify(geo):
    h,w=geo.shape
    assert not w%2
    n=h//2
    z=geo[:2*n].reshape(n,2,w//2,2)
    lo=np.where(z,z,0xffffffff).min(axis=(1,3))
    hi=z.max(axis=(1,3))
    count=np.count_nonzero(z,axis=(1,3))
    other=int(count[(hi!=lo)&(hi!=0)].sum())
    same=int(count[(hi==lo)&(count==4)].sum())
    partial=int(count[(hi==lo)&(count<4)].sum())
    border=int(np.count_nonzero(geo[2*n:]))
    assert same+partial+other+border==np.count_nonzero(geo)
    return same,partial,other,border
def allowed(draw,labels):
    mapping=np.full((23<<19,),255,dtype=np.uint8)
    for page,i,j,sz in draw:
        a=(page<<19)
        mapping[a+i:a+j]=labels[page][i:j]
    return mapping
def verify_full(g,s,r,permitted):
    stats=Counter()
    collect=set()
    for y,b in blocks(g,s,r,AUX):
        v=np.concatenate([b[t] for t in AUX],axis=2)
        k=v[:,:,0]
        hit=k!=0
        geo=k&GEO
        assert np.all(v[~hit]==0)
        values=v[:,:,1:].view('<f4')
        assert np.isfinite(values).all() and (values[:,:,12][hit]>=np.float32(.01)).all()
        m=np.rint(values[:,:,13])
        mat=(k>>24)&127
        assert np.all(np.where((m>=0)&(m<127),m,127)==mat)
        refs=permitted[geo[hit]]
        assert np.all(refs!=255)
        stats['source_tag_diff']+=int(np.count_nonzero(refs!=mat[hit]))
        stats['stamp']+=int(np.count_nonzero(hit))
        stats['branch']+=int(np.count_nonzero(k&HI))
        for label,num in zip(['single','single_partial','multiple','edge'],classify(geo)):stats[label]+=num
        if s==558:
            for i in TARGET:
                collect.update((np.flatnonzero(geo==((7<<19)|i))+W*y).tolist())
    stats['focus_count']=len(collect)
    return dict(stats),collect
def locations(s,tags):
    # Within serial, compare all distinct field buffers to one representative.
    # The full union is used only as an address list. Pairing is done later.
    seen=set()
    for t in [*AUX,'main']:
        variants={}
        for g,r in FRAMES:variants.setdefault(tags[g,s,r][t],(g,r))
        for g,r in list(variants.values())[1:]:
            for (y,z),(y2,v) in zip(blocks(GROUPS[0],s,0,[t]),blocks(g,s,r,[t])):
                assert y==y2
                idx=np.flatnonzero(np.any(z[t]!=v[t],axis=2))
                seen.update((idx+y*W).tolist())
    return seen
def gather(g,s,r,needed):
    keys=sorted(needed)
    cells={k:[] for k in keys}
    for t in [*AUX,'main','mainZ']:
        sz=4*AUX.get(t,1)
        fmt=struct.Struct('<'+'I'*(sz//4))
        with fname(g,s,r,t).open('rb') as inp:
            for k in keys:
                inp.seek(k*sz)
                cells[k].extend(fmt.unpack(inp.read(sz)))
    for k,x in cells.items():test_valid(x[:15])
    return cells
def run():
    mode()
    tags,draw=meta(auth())
    old,six=focus()
    raw=np.frombuffer(zlib.decompress(read(R5/'tags.z','c19b34b23d955ac15ec15768296a2c3ae5fc2a1f5b2ce1197709c897bccd3958')),'u1')
    assert len(raw)==8366240
    labels={}
    for p,v in pages().items():
        j=int(v['tag_byte_offset'])
        labels[p]=raw[j:j+int(v['triangles'])]
        assert sha(labels[p])==v['tag_sha']
    census=[]
    records=[]
    for s in SER:
        seen=locations(s,tags)
        requested=seen|(set(old) if s==558 else set())
        # y parity must be tested separately, since W is not a power of two.
        neighborhood={y*W+x for idx in requested for y in (idx//W,(idx//W)^1) for x in (idx%W,(idx%W)^1) if y<H}
        lookup=allowed(draw[s],labels)
        valid={}
        for g,r in FRAMES:
            sign=tuple(tags[g,s,r][t] for t in AUX)
            if sign not in valid:valid[sign]=verify_full(g,s,r,lookup)
            stat,actual=valid[sign]
            census.append(dict(group=g,serial=s,rep=r,**stat,requested=len(requested),extras=len(neighborhood-requested),
                     focus_unexpected=len(actual-set(old)) if s==558 else 0,focus_absent=len(set(old)-actual) if s==558 else 0))
            if not requested:continue
            cells=gather(g,s,r,neighborhood)
            for k,v in cells.items():
                records.append(dict(group=g,**hist(s,k),rep=r,site=int(k in requested),union=int(k in seen),
                                    **dict(zip(NAMES+[ 'bgra','depth'],map(hex8,v)))))
        print('serial',s,'union',len(seen),'sample+quad',len(neighborhood),flush=True)
    save('census.csv',census)
    save('samples.csv',records)
if __name__=='__main__':run()
